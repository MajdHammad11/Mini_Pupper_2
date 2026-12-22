# Demo runbook: new Ubuntu 24.04 laptop to Gazebo simulation to person follower

Every command in order. `[LAPTOP]` = terminal on the laptop, `[ROBOT]` = SSH session on the Mini Pupper 2.
Status `[x]` = worked on the development PC and robot on 2026-12-22. The laptop install itself was not re-run on a clean machine.

---

## Part 1. Set up the laptop (once, 30 to 60 min, needs internet)

Requirements: Ubuntu **24.04**, about 10 GB free disk.

### 1.1 [x] [LAPTOP] ROS 2 Jazzy

```bash
sudo apt update && sudo apt install -y software-properties-common curl git
sudo add-apt-repository -y universe
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F "tag_name" | awk -F\" '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME:-${VERSION_CODENAME}})_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
sudo apt install -y ros-jazzy-desktop ros-dev-tools ros-jazzy-teleop-twist-keyboard ros-jazzy-image-transport-plugins
```

Check: `ls /opt/ros` prints `jazzy`.

### 1.2 [x] [LAPTOP] Workspace and build

```bash
source /opt/ros/jazzy/setup.bash
mkdir -p ~/ros2_ws/src && cd ~/ros2_ws/src
git clone https://github.com/mangdangroboticsclub/mini_pupper_ros.git -b ros2-jazzy mini_pupper_ros
vcs import --recursive < mini_pupper_ros/.minipupper.repos
cd ~/ros2_ws
sudo rosdep init          # an error saying it is already initialised is fine
rosdep update
rosdep install --from-paths src --ignore-src -r -y
pip3 install --user --break-system-packages simple_pid
colcon build --symlink-install
```

Check: `Summary: 16 packages finished`, no failed packages. Use the `ros2-jazzy` branch (the default `ros2-dev` is Humble and fails).

### 1.3 [x] [LAPTOP] Python packages for person detection

```bash
pip3 install --user --break-system-packages "numpy<2" onnxruntime flask motpy
sudo apt install -y ros-jazzy-imu-filter-madgwick ros-jazzy-tf-transformations
python3 -c "import onnxruntime, cv2; print('ok')"
```

### 1.4 [x] [LAPTOP] Environment

```bash
cat >> ~/.bashrc <<'EOF'
source /opt/ros/jazzy/setup.bash
source ~/ros2_ws/install/setup.bash
export ROBOT_MODEL=mini_pupper_2
export ROS_DOMAIN_ID=42
export GZ_SIM_RESOURCE_PATH=$GZ_SIM_RESOURCE_PATH:$HOME/ros2_ws/src/mini_pupper_ros
EOF
```

**Close the terminal and open a new one**, then check: `echo $ROBOT_MODEL $ROS_DOMAIN_ID` prints `mini_pupper_2 42`.

### 1.5 [LAPTOP] Our demo files

```bash
git clone https://github.com/MajdHammad11/Mini_Pupper_2_docs.git ~/Mini_Pupper_2_docs
```

(Or copy the folder from a USB stick to `~/Mini_Pupper_2_docs`. The commands below assume that path.)

---

## Part 2. Gazebo simulation with keyboard (no robot needed) [x]

```bash
# [LAPTOP] terminal 1. The first start can take a minute.
ros2 launch mini_pupper_simulation bringup.launch.py
```

```bash
# [LAPTOP] terminal 2. Click this terminal first, so it gets the keys.
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```

Keys: `z` slower (press 3 to 5 times first), `i` forward, `j` / `l` turn, `k` stop. `No clock received` warnings are harmless.

**Close Gazebo (Ctrl+C in both terminals) before using the real robot**: both listen to `/cmd_vel`.

---

## Part 3. Real robot: person follower

### 3.1 Before you start

- Robot battery charged (green LED, robot off while charging). It lasts about 30 minutes in use.
- Robot and laptop on the **same Wi-Fi** (a phone hotspot is safest; university Wi-Fi often blocks ROS discovery). The robot shows its IP on its LCD.
- Robot on its stand for the first test; on the **floor** for following (never on a table).

### 3.2 [LAPTOP] SSH key (once per laptop)

```bash
ssh-keygen -t ed25519            # press Enter for the defaults
ssh-copy-id ubuntu@<ROBOT_IP>    # type the robot password yourself, once
ssh ubuntu@<ROBOT_IP>            # must log in without a password
```

`Host key verification failed`: check the IP matches the LCD, then `ssh-keygen -R <ROBOT_IP>`.

### 3.3 [x] [ROBOT] terminal 1: camera (JPEG stream)

```bash
# [LAPTOP]
ssh ubuntu@<ROBOT_IP>
```

```bash
# [ROBOT]
python3 -c "from MangDang.mini_pupper.ESP32Interface import ESP32Interface; print(ESP32Interface().get_power_status())"   # volt above 6.5
sudo systemctl stop robot web-controller joystick
echo $ROS_DOMAIN_ID   # must print 42
ros2 run v4l2_camera v4l2_camera_node --ros-args -p image_size:="[320,240]" -p output_encoding:=rgb8 -p image_raw.compressed.jpeg_quality:=60
```

Red `Permission denied` and `Unable to open camera calibration file` lines are harmless.

### 3.4 [x] [ROBOT] terminal 2: bringup (the legs energize)

```bash
# [LAPTOP]
ssh ubuntu@<ROBOT_IP>
```

```bash
# [ROBOT]
ros2 launch mini_pupper_bringup bringup.launch.py
```

Ready when it prints `Configured and activated simple_quadruped_controller`. Expected and harmless: the LiDAR error (`ldlidar communication is abnormal`, no LiDAR fitted), `Overrun` and `Failed to meet update rate` warnings.

### 3.5 [x] [LAPTOP] check the link

```bash
ros2 control list_controllers          # both controllers "active"
ros2 topic hz /image_raw/compressed    # about 30 Hz; Ctrl+C
```

### 3.6 [x] [LAPTOP] optional: keyboard drive

```bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard   # z a few times, i, k. Ctrl+C before 3.7
```

### 3.7 [x] [LAPTOP] person follower, dry run (robot does not move)

```bash
python3 ~/Mini_Pupper_2_docs/person_follower.py
```

Two windows open:
- the camera with a green box on the person, the fps and the command;
- **RViz**, started automatically: the 3D robot model moving with the real legs, a **green cylinder where the person is** (with the estimated distance), and the annotated camera image. RViz closes when the follower stops. Use `-p rviz:=false` to run without it.

The terminal prints `would send ...`.

### 3.8 [x] [LAPTOP] person follower, driving

```bash
python3 ~/Mini_Pupper_2_docs/person_follower.py --ros-args -p drive:=true
```

Stand about 2 m in front of the robot and walk slowly backwards and sideways. It turns toward you, walks while you are farther than about 1.2 m, and stops at about 1 m. **Ctrl+C = robot stands still.** It also stops by itself when it loses you or the video.

Tuning if needed: `-p max_angular:=0.8` (turns softer), `-p target_width:=0.30` (stops farther away), `-p max_linear:=0.10` (walks slower).

In RViz the robot stays in the centre (fixed frame `base_link`) and the person cylinder swings to the front as the robot turns toward you. To see the robot travel across the grid instead, set **Global Options > Fixed Frame** to `odom` (estimated position; it drifts).

Tested with the real robot (2026-12-23): RViz starts with the follower, the green person cylinder and the annotated camera image appear, and the robot follows in drive mode.

**Known issue: the legs in RViz can stay frozen** while the real robot walks. Cause (MangDang's `mini_pupper_hardware` driver, not our code): after a single slow servo read (more than 10 ms, the Pi is busy with camera + bringup), every later reply is paired with the wrong request (`Invalid get_position response` in the robot's `~/.ros/log/ros2_control_node_*.log`), so `/joint_states` stops changing. Walking is not affected. A restart of bringup clears it until the next slow read. A 4-line fix in `esp32_interface.cpp` (drain stale replies before each request) is described in `archive/BRINGUP.md`; it was not applied.

### 3.9 [LAPTOP] RViz on its own (without the follower)

```bash
rviz2 -d ~/Mini_Pupper_2_docs/mini_pupper_live.rviz
```

The robot model works; the camera panel and person marker stay empty unless the follower runs.

### 3.10 Shut down

1. [LAPTOP] Ctrl+C in the follower (and teleop, RViz).
2. [ROBOT] Hold the body, Ctrl+C in bringup, then Ctrl+C in the camera.
3. [ROBOT] `sudo poweroff`, wait for the LCD to go dark.

---

## If something goes wrong

| Symptom | Fix |
|---|---|
| `ros2 topic list` on the laptop shows no robot topics | Same Wi-Fi? `echo $ROS_DOMAIN_ID` is 42 on both? Robot terminals opened fresh? Try a phone hotspot. |
| Follower window opens but no picture | Camera (3.3) running? `ros2 topic hz /image_raw/compressed` on the laptop. |
| Robot does not move with `drive:=true` | Bringup (3.4) running and controllers active? Nothing else running (teleop, Gazebo, `tracking.launch.py`)? Stand farther than 1.2 m to make it walk. |
| Robot switches off | Battery empty. Charge with the robot off. |
| `ssh` asks for a password | Run `ssh-copy-id` (3.2). |
| Network fails completely | Show Part 2 (simulation) instead. |
