#!/usr/bin/env python3
"""Mini Pupper 2 person follower: the robot streams JPEG frames, the PC detects and steers.

Runs on the PC (ROS 2 Jazzy sourced, mini_pupper_tracking built for its YOLO11n model).

  ROBOT  v4l2_camera + image_transport_plugins  ->  /image_raw/compressed  (JPEG, ~15 KB a frame)
  PC     this node: YOLO11n person detection    ->  /cmd_vel  (small, 10 Hz)
  ROBOT  bringup: twist_to_command -> Stanford gait, timed locally at 66 Hz

Only /cmd_vel crosses the Wi-Fi in the control direction, exactly like keyboard teleop, so the
gait timing never depends on the network. (mini_pupper_tracking instead sends /robot_command
from the PC at 66 Hz, and fights twist_to_command_node, which bringup also starts.)

Safe by default: it only PRINTS what it would send until -p drive:=true.
It publishes zero velocity when nobody is seen, when frames stop or get old, and on Ctrl+C.

  python3 person_follower.py                                  # dry run, window with boxes + RViz
  python3 person_follower.py --ros-args -p drive:=true        # robot turns and walks
  python3 person_follower.py --ros-args -p rviz:=false        # without RViz

RViz (mini_pupper_live.rviz, next to this file) starts automatically and closes on exit. It shows
the live robot model, a green cylinder where the person is estimated to be (bearing from the box
centre, distance from the box width), and the annotated camera image
(/person_follower/debug/compressed). Markers: /person_follower/markers, frame base_link.
  python3 person_follower.py --ros-args -p image_topic:=/image_raw   # raw images (heavy on Wi-Fi)
"""
import os
import time

import cv2
import numpy as np
import onnxruntime as ort
import rclpy
from ament_index_python.packages import get_package_share_directory
from geometry_msgs.msg import Twist
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import CompressedImage, Image
from visualization_msgs.msg import Marker, MarkerArray
import math
import subprocess

PERSON = 0  # COCO class id


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


class PersonDetector:
    """YOLO11n ONNX (1x3xSxS input, 1x84xN output), person class only."""

    def __init__(self, model_path, conf=0.5, nms=0.45):
        self.sess = ort.InferenceSession(model_path, providers=['CPUExecutionProvider'])
        self.input_name = self.sess.get_inputs()[0].name
        self.size = int(self.sess.get_inputs()[0].shape[2])
        self.conf, self.nms = conf, nms

    def __call__(self, bgr):
        h, w = bgr.shape[:2]
        s = self.size / max(h, w)
        nw, nh = int(round(w * s)), int(round(h * s))
        left, top = (self.size - nw) // 2, (self.size - nh) // 2
        canvas = np.full((self.size, self.size, 3), 114, np.uint8)
        canvas[top:top + nh, left:left + nw] = cv2.resize(bgr, (nw, nh))
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        pred = np.squeeze(self.sess.run(None, {self.input_name: blob})[0]).T  # N x 84
        scores = pred[:, 4 + PERSON]
        keep = scores > self.conf
        if not np.any(keep):
            return []
        cx, cy, bw, bh = pred[keep, 0], pred[keep, 1], pred[keep, 2], pred[keep, 3]
        scores = scores[keep]
        x1 = (cx - bw / 2 - left) / s
        y1 = (cy - bh / 2 - top) / s
        boxes = np.stack([x1, y1, bw / s, bh / s], axis=1)
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), self.conf, self.nms)
        out = []
        for i in np.array(idx).flatten():
            x, y, bw_, bh_ = boxes[i]
            out.append((float(clamp(x, 0, w)), float(clamp(y, 0, h)),
                        float(clamp(x + bw_, 0, w)), float(clamp(y + bh_, 0, h)), float(scores[i])))
        return out


class PersonFollower(Node):
    def __init__(self):
        super().__init__('person_follower')
        p = self.declare_parameter
        p('drive', False)                 # False = dry run, nothing published on /cmd_vel
        p('image_topic', '/image_raw/compressed')
        p('model', os.path.join(get_package_share_directory('mini_pupper_tracking'), 'models', 'yolo11n.onnx'))
        p('confidence', 0.5)
        p('show', True)                   # OpenCV window with boxes and numbers
        # The Stanford gait toggles trot/rest on every zero <-> non-zero command change, and small
        # yaw rates barely turn it (mini_pupper_tracking ignores < 0.65 rad/s). So: firm minimum
        # rates, and hysteresis so the command does not flicker between moving and stopped.
        p('max_linear', 0.15)             # m/s, walking toward the person (controller limit 0.20)
        p('min_linear', 0.06)             # m/s, slowest walking speed used
        p('max_angular', 1.0)             # rad/s
        p('min_angular', 0.5)             # rad/s, slowest turn used
        p('k_angular', 1.5)               # rad/s per unit of horizontal error (-1 .. +1)
        p('turn_start', 0.20)             # start turning when the person is this far off centre
        p('turn_stop', 0.08)              # keep turning until they are this close to centre
        p('target_width', 0.35)           # stop walking when the box is this wide (about 1 m away)
        p('walk_start', 0.28)             # start walking when the box is narrower than this
        p('lost_timeout', 0.5)            # s without a detection -> stop
        p('max_frame_age', 0.5)           # s; older frames (clock-synced machines only) -> stop
        p('rviz', True)                   # start RViz with mini_pupper_live.rviz, close it on exit
        p('rviz_config', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'mini_pupper_live.rviz'))
        p('camera_hfov_deg', 62.2)        # Pi camera v2 horizontal field of view
        p('person_width_m', 0.45)         # assumed shoulder width, for the distance estimate
        p('camera_x_m', 0.10)             # camera ahead of base_link (marker position only)

        self.detector = PersonDetector(self.get_parameter('model').value, self.get_parameter('confidence').value)
        self.get_logger().info(f'model {os.path.basename(self.get_parameter("model").value)}, input {self.detector.size}px')

        self.target = None          # (x1, y1, x2, y2) of the followed person, image pixels
        self.err = 0.0              # -1 (far left) .. +1 (far right)
        self.width = 0.0            # box width / image width
        self.last_seen = 0.0
        self.last_frame = 0.0
        self.frame_age = None
        self.cmd = Twist()
        self.turning = False
        self.walking = False
        self.n_frames, self.t_stats, self.infer_ms, self.fps = 0, time.monotonic(), 0.0, 0.0
        self.show = self.get_parameter('show').value and bool(os.environ.get('DISPLAY'))

        # Newest frame only: never queue old images behind a slow link.
        qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT, history=HistoryPolicy.KEEP_LAST)
        topic = self.get_parameter('image_topic').value
        if topic.endswith('/compressed'):
            self.create_subscription(CompressedImage, topic, self.on_compressed, qos)
        else:
            self.create_subscription(Image, topic, self.on_raw, qos)
        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
        # For RViz: annotated camera image and a marker where the person is estimated to be
        self.dbg_pub = self.create_publisher(CompressedImage, '/person_follower/debug/compressed', 1)  # reliable: any viewer matches
        self.marker_pub = self.create_publisher(MarkerArray, '/person_follower/markers', 10)
        self.create_timer(0.1, self.on_timer)
        self.rviz = None
        if self.get_parameter('rviz').value and os.environ.get('DISPLAY'):
            cfg = self.get_parameter('rviz_config').value
            if os.path.isfile(cfg):
                self.rviz = subprocess.Popen(['rviz2', '-d', cfg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.get_logger().info(f'RViz started with {cfg}')
            else:
                self.get_logger().warn(f'RViz config not found: {cfg}')
        mode = 'DRIVING' if self.get_parameter('drive').value else 'dry run (not driving)'
        self.get_logger().info(f'person_follower started: {mode}, images from {topic}')

    # ---------- images ----------
    def on_compressed(self, msg):
        bgr = cv2.imdecode(np.frombuffer(msg.data, np.uint8), cv2.IMREAD_COLOR)
        if bgr is None:
            self.get_logger().error(f'cannot decode image (format {msg.format})', throttle_duration_sec=5.0)
            return
        self.process(bgr, msg.header.stamp)

    def on_raw(self, msg):
        buf = np.frombuffer(msg.data, np.uint8)
        try:
            if msg.encoding == 'rgb8':
                bgr = cv2.cvtColor(buf.reshape(msg.height, msg.step // 3, 3)[:, :msg.width], cv2.COLOR_RGB2BGR)
            elif msg.encoding == 'bgr8':
                bgr = buf.reshape(msg.height, msg.step // 3, 3)[:, :msg.width].copy()
            elif msg.encoding in ('yuv422_yuy2', 'yuyv'):
                bgr = cv2.cvtColor(buf.reshape(msg.height, msg.step // 2, 2)[:, :msg.width], cv2.COLOR_YUV2BGR_YUYV)
            else:
                raise ValueError('unsupported encoding')
        except Exception as exc:
            self.get_logger().error(f'cannot convert image ({msg.encoding}): {exc}', throttle_duration_sec=5.0)
            return
        self.process(bgr, msg.header.stamp)

    def process(self, bgr, stamp):
        now = time.monotonic()
        self.last_frame = now
        if stamp.sec or stamp.nanosec:
            wall = self.get_clock().now().nanoseconds * 1e-9
            self.frame_age = wall - (stamp.sec + stamp.nanosec * 1e-9)

        t0 = time.perf_counter()
        people = self.detector(bgr)
        self.infer_ms = 0.8 * self.infer_ms + 0.2 * (time.perf_counter() - t0) * 1000.0

        h, w = bgr.shape[:2]
        chosen = None
        if people:
            if self.target is not None:  # stay on the same person if they still overlap
                best = max(people, key=lambda b: iou(b, self.target))
                if iou(best, self.target) > 0.2:
                    chosen = best
            if chosen is None:            # otherwise the biggest (closest) person
                chosen = max(people, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
            self.target = chosen[:4]
            self.err = ((chosen[0] + chosen[2]) / 2.0 - w / 2.0) / (w / 2.0)
            self.width = (chosen[2] - chosen[0]) / w
            self.last_seen = now

        self.n_frames += 1
        if now - self.t_stats >= 2.0:
            self.fps = self.n_frames / (now - self.t_stats)
            self.n_frames, self.t_stats = 0, now
            age = f'{self.frame_age * 1000:.0f} ms' if self.frame_age is not None else 'n/a'
            self.get_logger().info(f'{self.fps:.1f} fps in, YOLO {self.infer_ms:.1f} ms, frame age {age}, '
                                   f'{len(people)} people, cmd x={self.cmd.linear.x:.2f} z={self.cmd.angular.z:.2f}')

        want_image = self.show or self.dbg_pub.get_subscription_count() > 0
        if want_image:
            self.annotate(bgr, people, chosen)
            if self.dbg_pub.get_subscription_count() > 0:
                out = CompressedImage(format='jpeg', data=cv2.imencode('.jpg', bgr, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes())
                out.header.stamp = self.get_clock().now().to_msg()
                out.header.frame_id = 'camera_link'
                self.dbg_pub.publish(out)
            if self.show:
                cv2.imshow('Mini Pupper person follower', cv2.resize(bgr, (w * 2, h * 2)))
                cv2.waitKey(1)
        if people:
            self.publish_marker()

    def publish_marker(self):
        """Cylinder + label where the followed person is, in base_link (robot frame).

        Bearing from the box centre and the camera field of view; distance from the box width,
        assuming a person about person_width_m wide. A rough estimate, for visualisation only.
        """
        g = lambda n: self.get_parameter(n).value  # noqa: E731
        half_fov = math.radians(g('camera_hfov_deg')) / 2.0
        bearing = -math.atan(self.err * math.tan(half_fov))          # left of centre = positive (ROS)
        dist = g('person_width_m') / (2.0 * math.tan(half_fov) * max(self.width, 1e-3))
        dist = clamp(dist, 0.3, 6.0)
        x = g('camera_x_m') + dist * math.cos(bearing)
        y = dist * math.sin(bearing)
        markers = MarkerArray()
        for mid, kind in ((0, Marker.CYLINDER), (1, Marker.TEXT_VIEW_FACING)):
            m = Marker()
            m.header.frame_id = 'base_link'   # stamp 0 = use the latest transform
            m.ns, m.id, m.type, m.action = 'person', mid, kind, Marker.ADD
            m.pose.orientation.w = 1.0
            m.pose.position.x, m.pose.position.y = x, y
            m.lifetime.nanosec = 500_000_000  # disappears 0.5 s after the person is lost
            if kind == Marker.CYLINDER:
                m.pose.position.z = 0.85
                m.scale.x = m.scale.y = 0.35
                m.scale.z = 1.7
                m.color.r, m.color.g, m.color.b, m.color.a = 0.1, 0.9, 0.2, 0.6
            else:
                m.pose.position.z = 1.9
                m.scale.z = 0.15
                m.color.r = m.color.g = m.color.b = m.color.a = 1.0
                m.text = f'person {dist:.1f} m'
            markers.markers.append(m)
        self.marker_pub.publish(markers)

    def annotate(self, bgr, people, chosen):
        for b in people:
            colour = (0, 255, 0) if b is chosen else (0, 160, 255)
            cv2.rectangle(bgr, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), colour, 2)
            cv2.putText(bgr, f'{b[4]:.2f}', (int(b[0]), max(12, int(b[1]) - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, colour, 1)
        h, w = bgr.shape[:2]
        cv2.line(bgr, (w // 2, 0), (w // 2, h), (255, 255, 255), 1)
        age = f'{self.frame_age * 1000:.0f}ms' if self.frame_age is not None else '-'
        mode = 'DRIVE' if self.get_parameter('drive').value else 'DRY'
        text = f'{mode} {self.fps:.0f}fps yolo {self.infer_ms:.0f}ms age {age} x={self.cmd.linear.x:.2f} z={self.cmd.angular.z:+.2f}'
        cv2.putText(bgr, text, (4, h - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 0), 3)
        cv2.putText(bgr, text, (4, h - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (255, 255, 255), 1)

    # ---------- control, 10 Hz ----------
    def on_timer(self):
        g = lambda n: self.get_parameter(n).value  # noqa: E731
        now = time.monotonic()
        tw = Twist()
        seen = (now - self.last_seen) < g('lost_timeout')
        fresh = (now - self.last_frame) < g('lost_timeout') and (
            self.frame_age is None or self.frame_age < g('max_frame_age'))
        if seen and fresh:
            # hysteresis: start beyond turn_start, stop inside turn_stop
            if self.turning:
                self.turning = abs(self.err) > g('turn_stop')
            else:
                self.turning = abs(self.err) > g('turn_start')
            if self.turning:
                # person on the right (err > 0) -> turn right (negative z)
                rate = clamp(g('k_angular') * abs(self.err), g('min_angular'), g('max_angular'))
                tw.angular.z = -rate if self.err > 0 else rate
            if self.walking:
                self.walking = self.width < g('target_width')
            else:
                self.walking = self.width < g('walk_start')
            if self.walking:
                gap = clamp((g('target_width') - self.width) / g('target_width'), 0.0, 1.0)
                tw.linear.x = clamp(g('max_linear') * gap * 2.0, g('min_linear'), g('max_linear'))
        else:
            self.turning = self.walking = False
            if seen and not fresh:
                self.get_logger().warn('frames are late or stopped: standing still', throttle_duration_sec=2.0)
        self.cmd = tw
        if g('drive'):
            self.pub.publish(tw)
        elif seen:
            self.get_logger().info(f'would send linear.x={tw.linear.x:.3f} angular.z={tw.angular.z:+.3f} '
                                   f'(person at {self.err:+.2f}, width {self.width:.0%})', throttle_duration_sec=1.0)

    def stop(self):
        if self.get_parameter('drive').value:
            for _ in range(3):
                self.pub.publish(Twist())
                time.sleep(0.05)
        if self.rviz is not None and self.rviz.poll() is None:
            self.rviz.terminate()
            try:
                self.rviz.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.rviz.kill()


def main():
    # Keep the context valid after Ctrl+C so stop() can still publish a zero Twist
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = PersonFollower()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.stop()
        cv2.destroyAllWindows()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
