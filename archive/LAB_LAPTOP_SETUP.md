# Mini Pupper 2 lab demo: laptop setup and run sheet

Everything a new laptop needs to run ROS 2 with the Mini Pupper 2: simulation, camera, RViz, keyboard control, red-colour follower and person tracking.

Status marks: `[x]` worked on the development PC or robot on 2026-12-22, `[ ]` written but not tested yet. Nothing here was re-run on a clean laptop.

## What was proven and what was not

| Item | Status |
|---|---|
| ROS 2 Jazzy install, `ros2-jazzy` workspace build (16 packages) on a PC | [x] |
| Gazebo simulation with keyboard control | [x] |
| Robot: ROS 2 Jazzy base, workspace build (11 packages), camera node | [x] |
| Camera image from the robot to the PC over Wi-Fi (about 24 Hz at 320x240) | [x] |
| YOLO11n model loads on the PC (about 6 ms per frame) | [x] |
| `red_follower.py` colour detection on test images, dry-run node starts | [x] |
| Robot bringup, controllers active, `/joint_states` 100 Hz, `/imu/data` | [x] |
| Keyboard control of the real robot (on the stand; floor not yet) | [x] |
| RViz with the live robot model and camera; legs move with the real robot | [x] |
| Person tracking with the real camera: detection box in the web view, robot turns toward the person (slow, laggy) | [x] |
| Robot sends JPEG (`/image_raw/compressed`, 10 KB a frame at quality 60, 23x less than raw) | [x] |
| `person_follower.py` dry run on the real camera: 17 to 30 fps, YOLO 6 to 8 ms, correct turn/walk commands | [x] |
| `person_follower.py` with `drive:=true`: robot turns toward and follows the person | [x] section E2 |
| `red_follower.py` with a real red object, and with `drive:=true` | [!] no output (no red in view); stop bug fixed afterwards, not retested |
| SLAM and Nav2 | [-] this robot has no LiDAR |

Everything was tested on the development PC, not yet on the lab laptop. For the presentation, rely on D (bringup, teleop, RViz twin) and E2 (person follower). E (MangDang's tracking) works but is laggy and only turns. Show the red follower only if it passes a retest.

## 0. Requirements

- Ubuntu **24.04** on the laptop, installed natively or dual-boot. ROS 2 Jazzy only runs on 24.04. A Humble machine cannot talk to this robot.
- Internet access for the install, about 10 GB of disk space, and 30 to 60 minutes.
- The robot runs Ubuntu 24.04 and ROS 2 Jazzy with the `ros2-jazzy` branch of `mini_pupper_ros`. Both machines must use the same ROS distribution.

## 1. Install ROS 2 Jazzy

```bash
sudo apt update && sudo apt install -y software-properties-common curl git
sudo add-apt-repository -y universe
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F "tag_name" | awk -F\" '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME:-${VERSION_CODENAME}})_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
sudo apt install -y ros-jazzy-desktop ros-dev-tools ros-jazzy-teleop-twist-keyboard
```

Check: `ls /opt/ros` prints `jazzy`.

## 2. Code, dependencies, build

```bash
source /opt/ros/jazzy/setup.bash
mkdir -p ~/ros2_ws/src && cd ~/ros2_ws/src
git clone https://github.com/mangdangroboticsclub/mini_pupper_ros.git -b ros2-jazzy mini_pupper_ros
vcs import --recursive < mini_pupper_ros/.minipupper.repos
cd ~/ros2_ws
sudo rosdep init
rosdep update
sudo apt update
rosdep install --from-paths src --ignore-src -r -y
pip3 install --user --break-system-packages simple_pid
colcon build --symlink-install
```

- `sudo rosdep init` prints an error if rosdep was already set up. Ignore it.
- Use the `ros2-jazzy` branch. The default branch `ros2-dev` is for Humble.
- Check: `colcon` ends with `Summary: 16 packages finished`, no failed packages.

## 3. Extra packages for the camera and tracking demos

```bash
pip3 install --user --break-system-packages "numpy<2" flask onnxruntime motpy
sudo apt install -y ros-jazzy-imu-filter-madgwick ros-jazzy-tf-transformations
```

Check: `python3 -c "import onnxruntime, flask, motpy"` prints nothing and no error.

## 4. Environment

```bash
cat >> ~/.bashrc <<'EOF'
source /opt/ros/jazzy/setup.bash
source ~/ros2_ws/install/setup.bash
export ROBOT_MODEL=mini_pupper_2
export ROS_DOMAIN_ID=42
export GZ_SIM_RESOURCE_PATH=$GZ_SIM_RESOURCE_PATH:$HOME/ros2_ws/src/mini_pupper_ros
EOF
source ~/.bashrc
echo $ROBOT_MODEL $ROS_DOMAIN_ID
```

It prints `mini_pupper_2 42`. Open a new terminal after editing `.bashrc`: a terminal that was already open keeps the old values.

## 5. Copy the demo files from this folder

Copy `person_follower.py`, `red_follower.py`, `mini_pupper_live.rviz`, `BRINGUP.md` and this file to the laptop (USB stick or a git repository). The follower needs no build:

```bash
python3 ~/Mini_Pupper_2_docs/red_follower.py
```

(Adjust the path to wherever you put it.)

## 6. Talk to the robot over SSH

Each machine needs its own SSH key. Never copy the private key from another computer.

```bash
ssh-keygen -t ed25519
ssh-copy-id ubuntu@<ROBOT_IP>
ssh ubuntu@<ROBOT_IP>
```

`ssh-copy-id` asks for the robot's password once. Type it yourself. The robot's IP is shown on its LCD after it joins Wi-Fi.

## 7. Network (the most likely thing to go wrong in the lab)

- The laptop and the robot must be on the **same network**. The robot's IP changed three times today (four different addresses).
- Set the robot's Wi-Fi at home, before the lab: open `http://<ROBOT_IP>:8080/settings` and enter the lab network or your phone hotspot. It adds the network to `/etc/netplan/50-cloud-init.yaml` without removing the others, and applies it after a reboot. A wrong password just leaves the robot on a network it already knows.
- A phone hotspot or a small travel router is safer than a university network. Many networks block the multicast that ROS 2 uses for discovery, or isolate clients from each other.
- Test before the demo: with the robot's camera running, `ros2 topic list` on the laptop must show `/image_raw`.
- If `ssh` stops with `Host key verification failed`, the laptop has an old key stored for that IP. After checking the IP matches the robot's LCD: `ssh-keygen -R <ROBOT_IP>`, then connect again.
- If a firewall is active on the laptop (`sudo ufw status`), allow traffic from the robot's network.

## 8. Demo run sheet

Open every robot terminal **after** logging in fresh (`ssh ubuntu@<ROBOT_IP>`), so `ROS_DOMAIN_ID=42` is set. Check with `echo $ROS_DOMAIN_ID` on the robot.

### A. Simulation (no robot needed) [x]

```bash
# laptop, terminal 1
ros2 launch mini_pupper_simulation bringup.launch.py
```

```bash
# laptop, terminal 2: click it first. z slows down, i forward, k stop, j/l turn.
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```

Close it before using the real robot. Both listen to `/cmd_vel`.

### B. Camera only (the servos do not move) [x]

```bash
# robot
ros2 run v4l2_camera v4l2_camera_node --ros-args -p image_size:="[320,240]" -p output_encoding:=rgb8 -p time_per_frame:="[1,10]"
```

```bash
# laptop
ros2 topic hz /image_raw
ros2 run rqt_image_view rqt_image_view
```

The robot needs `ros-jazzy-v4l2-camera` installed (done). The default 1024x768 at 30 Hz is too large for Wi-Fi, so keep the small size. The `Permission denied` and missing-calibration-file messages are harmless.

### C. Red-colour follower, dry run (the robot does not move) [!]

Not proven on the real camera: on 2026-12-22 it never printed `would send`, probably because no red object was in view. The stop-on-Ctrl+C bug was fixed afterwards; not retested.

```bash
# laptop, with the camera from B running
python3 ~/Mini_Pupper_2_docs/red_follower.py
```

It prints `would send ...` when it sees red. Open `/red_follower/debug` in `rqt_image_view` to see the green box.

### D. Robot moving [x]

**Put the robot on its stand with its feet off the ground, and keep hands clear of the legs.** Check the battery first: below about 6.5 V, charge before you start. A full session (bringup + camera + tracking) used the whole battery in about 30 minutes.

```bash
# robot: stop the walking software that comes on the image, or it fights ROS
sudo systemctl stop robot web-controller joystick
```

```bash
# robot, terminal 1: bringup. The servos energize and twitch into the standing pose.
ros2 launch mini_pupper_bringup bringup.launch.py
```

The LiDAR error (`ldlidar communication is abnormal`, process died) is expected: there is no LiDAR. `Overrun` warnings are expected too.

```bash
# laptop: check the connection
ros2 node list
ros2 control list_controllers
ros2 topic hz /joint_states
ros2 topic hz /imu/data
```

Pass: the controllers `joint_state_broadcaster` and `simple_quadruped_controller` are `active` and the topics publish (`/joint_states` about 100 Hz). Then:

```bash
# laptop: keyboard control. Press z several times first.
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```

```bash
# laptop: RViz digital twin. The legs move with the real robot; camera panel shows /image_raw if B runs.
rviz2 -d ~/Mini_Pupper_2_docs/mini_pupper_live.rviz
```

Stop teleop before starting the follower or tracking: they all send `/cmd_vel`.

```bash
# laptop: the follower drives the robot. Camera from B must also be running.
python3 ~/Mini_Pupper_2_docs/red_follower.py --ros-args -p drive:=true
```

It walks at up to 0.06 m/s and stops when it sees no red, when images stop, or on Ctrl+C.

### E. Person tracking [x]

MangDang's official package. Needs bringup (D) and the camera (B) running on the robot.

```bash
# laptop: YOLO detection and movement. Web view at http://localhost:5000
ros2 launch mini_pupper_tracking tracking.launch.py
```

What to expect (2026-12-22): the page can stay blank for a while until frames arrive, then shows a green box with an ID. The robot **turns and tilts its body** toward the person; it does not walk after them. It was slow and laggy with a nearly empty battery and weak Wi-Fi, so in the lab use a full battery and a hotspot close to the robot. Explain the delay to the audience instead of waiting in silence.

Keep `camera: false` in the robot's `mini_pupper_2.yaml`, so bringup does not start the camera with the large default image.

### E2. Person follower: robot streams, laptop computes (the main demo) [x]

Proven on 2026-12-22 on the development PC: smooth video (17 to 30 fps, about 25 ms delay) and the robot turned toward and followed the person. It walks only when the person is farther than about 1.2 m and stops at about 1 m; closer than that it only turns. Demo on the floor: stand about 2 m away and walk slowly backwards and sideways.

`person_follower.py` from this folder. The robot sends JPEG frames, the laptop runs YOLO11n and sends back only `/cmd_vel` (like teleop), so it stays smooth on Wi-Fi. It turns toward the person and walks until they are about 1 m away. Dry run by default; it stops when nobody is seen, when frames stop, and on Ctrl+C.

The robot already has `ros-jazzy-image-transport-plugins` installed.

```bash
# robot, terminal 1: camera with JPEG quality 60
ros2 run v4l2_camera v4l2_camera_node --ros-args -p image_size:="[320,240]" -p output_encoding:=rgb8 -p image_raw.compressed.jpeg_quality:=60
```

```bash
# robot, terminal 2: bringup (robot on its stand)
ros2 launch mini_pupper_bringup bringup.launch.py
```

```bash
# laptop: dry run first, a window shows the boxes, fps and the command
python3 ~/Mini_Pupper_2_docs/person_follower.py
```

```bash
# laptop: drive
python3 ~/Mini_Pupper_2_docs/person_follower.py --ros-args -p drive:=true
```

The laptop needs `onnxruntime` (section 3) and the built workspace (the model comes from `mini_pupper_tracking`). Do not run teleop or `tracking.launch.py` at the same time. If it turns too much or too little: `-p k_angular:=0.8` or `-p max_angular:=0.6`; stop distance: `-p target_width:=0.3` (farther) or `0.45` (closer).

### F. Shutting down

1. Laptop: press `k`, then Ctrl+C in teleop, the follower and the tracking nodes.
2. Robot: support the body, then Ctrl+C in bringup.
3. Robot: `sudo systemctl start robot web-controller` is optional. A reboot starts them again.
4. Robot: `sudo poweroff`. Wait for the LCD to go dark before unplugging or switching the battery.

## 9. Power

- The battery lasts about 30 minutes under load. Today the robot ran at about 6.6 to 6.9 V and was falling about 0.13 V every 10 minutes with the charger connected, so the charger does not hold the voltage up during use.
- The docs recommend a 5V/1A USB charger. Do not power the robot from anything above 8.4 V.
- Charge with the robot **off** until the LED is green. Allow about 2 hours from empty.
- To read the voltage on the robot (read-only):

```bash
python3 -c "
from MangDang.mini_pupper.ESP32Interface import ESP32Interface
print(ESP32Interface().get_power_status())"
```

- The camera works on the 5V adapter without the battery. The servos need the battery.

## 10. Problems met on 2026-12-22 and their fixes

| Symptom | Cause and fix |
|---|---|
| `colcon build` fails with `pthread_mutex_init was not declared` | Humble code on Jazzy. Use the `ros2-jazzy` branch and MangDang's lidar fork. |
| `rosdep`: no definition for `gazebo_ros2_control` | Same cause. Switch to `ros2-jazzy`. |
| `ssh`: `Host key verification failed` | The laptop has an old key for that IP. Check the IP, then `ssh-keygen -R <ip>`. |
| `bash: warning: setlocale: LC_ALL: cannot change locale` over SSH | Harmless. The robot only has `C.UTF-8`. |
| Camera topic visible on the laptop but no images | The terminal was opened before `ROS_DOMAIN_ID=42` was set, or the image is too large. Open a new session and use 320x240. |
| `ros2 topic list` empty | Wrong `ROS_DOMAIN_ID`, different networks, or multicast blocked. |
| Robot switches off a few minutes after boot | Low battery (the pack protection cuts power). Charge with the robot off. |
| `ssh` freezes after `apt install` on the robot | `needrestart` restarted the Wi-Fi service. Run installs with `sudo NEEDRESTART_MODE=l apt install ...`. |
| Robot's IP changed | It is on a different network or got a new address. Read the LCD. |
| `ssh -t` needed for `watch` | `ssh host 'watch ...'` has no terminal. Use `ssh -t`. |
| Bringup: `No such file or directory: 'xacro'` | On the robot: `sudo apt update && sudo NEEDRESTART_MODE=l apt install -y ros-jazzy-xacro ros-jazzy-joint-state-publisher python3-transforms3d` (done on this robot). |
| apt `404 Not Found` | Stale package list: `sudo apt update` first. |
| Bringup: LiDAR node dies | No LiDAR fitted. Ignore. |
| Tracking web page blank | No frames yet: check the camera (B) runs and `ros2 topic hz /image_raw` on the laptop. |

## 11. Before you leave home

- [ ] Robot charged to a green LED, charger packed.
- [ ] Robot's Wi-Fi set to the network you will use in the lab, and tested.
- [ ] Laptop passes section 2 (build) and section 8 A (simulation).
- [ ] SSH works from the laptop to the robot without a password prompt.
- [ ] Section 8 B shows a live picture on the laptop.
- [x] Section 8 D, E and E2 done once at home (development PC, 2026-12-22).
- [ ] Laptop passes section 8 E2 dry run (needs `onnxruntime` and the built workspace).
- [ ] 8 C retested with a clearly red object (optional; drop it from the demo if it fails).
- [ ] A stand for the robot, and a flat floor for the walking tests. Do not test on a table.
- [ ] The simulation (8 A) works as a backup if the robot or the network fails.
