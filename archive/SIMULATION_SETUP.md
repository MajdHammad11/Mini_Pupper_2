# Mini Pupper 2 simulation on a new Ubuntu 24.04 PC

Gets the Gazebo simulation of the Mini Pupper 2 running with keyboard control. No robot is needed.

Requirements: Ubuntu 24.04 and an internet connection. ROS 2 Jazzy only runs on 24.04. A Humble machine cannot use the `ros2-jazzy` branch.

These are the commands that worked on the development PC (2026-12-22), written as one sequence. They were not re-run on a clean machine. If a step fails, note the first error message.

Status: `[x]` worked on the development PC.

## 1. Install ROS 2 Jazzy [x]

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

## 2. Get the code, install dependencies, build [x]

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
- The `ros2-jazzy` branch is required. The default branch (`ros2-dev`) is for Humble and fails on Jazzy.
- Check: `colcon` ends with `Summary: 16 packages finished` and no failed packages, including `mini_pupper_simulation`.

## 3. Environment (once) [x]

```bash
cat >> ~/.bashrc <<'EOF'
source /opt/ros/jazzy/setup.bash
source ~/ros2_ws/install/setup.bash
export ROBOT_MODEL=mini_pupper_2
export ROS_DOMAIN_ID=42
export GZ_SIM_RESOURCE_PATH=$GZ_SIM_RESOURCE_PATH:$HOME/ros2_ws/src/mini_pupper_ros
EOF
source ~/.bashrc
```

Check, in a new terminal:

```bash
echo $ROBOT_MODEL $ROS_DOMAIN_ID
ros2 pkg prefix mini_pupper_simulation
```

It prints `mini_pupper_2 42` and a path under `~/ros2_ws/install`.

## 4. Run the simulation [x]

Terminal 1:

```bash
ros2 launch mini_pupper_simulation bringup.launch.py
```

Wait for the Gazebo window. The first start can take a minute. The robot appears in `mini_pupper_home.world`.

Terminal 2. Click this terminal first so it has keyboard focus:

```bash
ros2 run teleop_twist_keyboard teleop_twist_keyboard
```

| Key | Action |
|---|---|
| `z` | lower the speed (press a few times first) |
| `i` | walk forward |
| `k` | stop |
| `j` / `l` | turn left / right |

Stop with Ctrl+C in both terminals and close Gazebo.

## Notes

- The repeated `[controller_manager] No clock received, using time argument instead!` warnings are harmless.
- Close the simulation before using a real robot on the same `ROS_DOMAIN_ID`. Both listen to `/cmd_vel`, so one keyboard would drive both.
- The repo's guide calls the launch file `main.launch.py`. The file that exists is `bringup.launch.py`.

## Optional: person-tracking demo dependencies

Only needed for the camera tracking application, not for the simulation:

```bash
pip3 install --user --break-system-packages "numpy<2" flask onnxruntime motpy
sudo apt install -y ros-jazzy-imu-filter-madgwick ros-jazzy-tf-transformations
```
