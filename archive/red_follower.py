#!/usr/bin/env python3
"""Follow the biggest red object seen by the Mini Pupper camera.

Runs on the PC (needs ROS 2 Jazzy sourced, cv_bridge and OpenCV).
Subscribes to /image_raw, publishes /cmd_vel and an annotated /red_follower/debug image.

Safe by default: it only PRINTS what it would do until you pass  -p drive:=true.
It publishes zero velocity when no red is seen, when images stop arriving, and on exit.

  ros2 run ... not needed, just run the file:
  python3 red_follower.py                        # dry run: debug image only, robot does not move
  python3 red_follower.py --ros-args -p drive:=true
"""
import time

import cv2
import numpy as np
import rclpy
from cv_bridge import CvBridge
from geometry_msgs.msg import Twist
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import Image


def find_red(bgr, min_area_frac=0.002):
    """Return (cx_norm, area_frac, (x, y, w, h)) of the biggest red blob, or None.

    cx_norm is -1 (far left) .. +1 (far right); area_frac is blob area / image area.
    """
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    low = cv2.inRange(hsv, (0, 120, 70), (10, 255, 255))
    high = cv2.inRange(hsv, (170, 120, 70), (180, 255, 255))
    mask = cv2.bitwise_or(low, high)
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    biggest = max(contours, key=cv2.contourArea)
    h_img, w_img = mask.shape
    area_frac = cv2.contourArea(biggest) / float(h_img * w_img)
    if area_frac < min_area_frac:
        return None
    x, y, w, h = cv2.boundingRect(biggest)
    cx = x + w / 2.0
    return (cx - w_img / 2.0) / (w_img / 2.0), area_frac, (x, y, w, h)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class RedFollower(Node):
    def __init__(self):
        super().__init__('red_follower')
        self.declare_parameter('drive', False)           # False = dry run, nothing is published to /cmd_vel
        self.declare_parameter('image_topic', '/image_raw')
        self.declare_parameter('max_linear', 0.06)       # m/s, slow on purpose
        self.declare_parameter('max_angular', 0.4)       # rad/s
        self.declare_parameter('k_angular', 0.6)
        self.declare_parameter('target_area', 0.12)      # stop when red fills this fraction of the image
        self.declare_parameter('center_deadband', 0.12)  # do not turn if red is within this of the centre
        self.declare_parameter('timeout', 0.5)           # s without a fresh red detection -> stop

        self.bridge = CvBridge()
        self.last_seen = 0.0
        self.err = 0.0
        self.area = 0.0
        self.pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.dbg = self.create_publisher(Image, '/red_follower/debug', 1)
        # Reliable, depth 1: only the newest frame is kept
        self.create_subscription(Image, self.get_parameter('image_topic').value, self.on_image, 1)
        self.create_timer(0.1, self.on_timer)
        mode = 'DRIVING' if self.get_parameter('drive').value else 'dry run (not driving)'
        self.get_logger().info(f'red_follower started: {mode}')

    def on_image(self, msg):
        try:
            bgr = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        except Exception as exc:  # unsupported encoding etc.
            self.get_logger().error(f'cannot convert image ({msg.encoding}): {exc}', throttle_duration_sec=5.0)
            return
        found = find_red(bgr)
        if found:
            self.err, self.area, (x, y, w, h) = found
            self.last_seen = time.monotonic()
            cv2.rectangle(bgr, (x, y), (x + w, y + h), (0, 255, 0), 2)
        cv2.line(bgr, (bgr.shape[1] // 2, 0), (bgr.shape[1] // 2, bgr.shape[0]), (255, 255, 255), 1)
        self.dbg.publish(self.bridge.cv2_to_imgmsg(bgr, encoding='bgr8'))

    def on_timer(self):
        tw = Twist()
        fresh = (time.monotonic() - self.last_seen) < self.get_parameter('timeout').value
        if fresh:
            p = self.get_parameter
            if abs(self.err) > p('center_deadband').value:
                # red on the right (err > 0) -> turn right (negative z)
                tw.angular.z = clamp(-p('k_angular').value * self.err, -p('max_angular').value, p('max_angular').value)
            if self.area < p('target_area').value:
                tw.linear.x = p('max_linear').value * clamp(1.0 - self.area / p('target_area').value, 0.3, 1.0)
        if self.get_parameter('drive').value:
            self.pub.publish(tw)
        elif fresh:
            self.get_logger().info(
                f'would send linear.x={tw.linear.x:.3f} angular.z={tw.angular.z:.3f} '
                f'(red at {self.err:+.2f}, fills {self.area:.1%})', throttle_duration_sec=1.0)

    def stop(self):
        if self.get_parameter('drive').value:
            self.pub.publish(Twist())


def main():
    # Keep the context valid after Ctrl+C so stop() can still publish a zero Twist
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = RedFollower()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.stop()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
