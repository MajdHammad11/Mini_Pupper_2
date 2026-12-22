# Mohammd laptop file: prepare a new Ubuntu 24.04 laptop and run the Mini Pupper 2 simulation

Prepares a new laptop as a Mini Pupper 2 ROS 2 workspace and runs the Gazebo simulation. No robot is needed for this file. The robot, camera and tracking steps are in `LAB_LAPTOP_SETUP.md`.

Requirements: Ubuntu **24.04** (ROS 2 Jazzy does not run on other versions, and a Humble machine cannot use the `ros2-jazzy` branch), internet access, about 10 GB of free disk space, and 30 to 60 minutes.

Status: `[x]` worked on the development PC on 2026-12-22. The whole sequence was not re-run on a clean laptop, so if a step fails, note the first error message.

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

## 2. Create the workspace and build it [x]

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
- Use the `ros2-jazzy` branch. The default branch `ros2-dev` is for Humble and fails on Jazzy.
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

Open a **new terminal**, then check:

```bash
echo $ROBOT_MODEL $ROS_DOMAIN_ID
ros2 pkg prefix mini_pupper_simulation
```

It prints `mini_pupper_2 42` and a path under `~/ros2_ws/install`.

## 4. Extra packages for the camera and tracking demos

Not needed for the simulation. Install them now so the laptop is ready for the robot demos.

```bash
pip3 install --user --break-system-packages "numpy<2" flask onnxruntime motpy
sudo apt install -y ros-jazzy-imu-filter-madgwick ros-jazzy-tf-transformations
```

Check: `python3 -c "import onnxruntime, flask, motpy"` prints nothing and no error.

## 5. Run the simulation [x]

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
- Close the simulation before using the real robot on the same `ROS_DOMAIN_ID`. Both listen to `/cmd_vel`, so one keyboard would drive both.
- The repo's guide calls the launch file `main.launch.py`. The file that exists is `bringup.launch.py`.
- Open a new terminal after editing `~/.bashrc`. A terminal that was already open keeps the old settings.

## Files to copy to this laptop

From the `Mini_Pupper_2_docs` folder: `red_follower.py` (the red-colour follower, needs no build), `BRINGUP.md` (the full record) and `LAB_LAPTOP_SETUP.md` (robot, camera, tracking and the run sheet). Copy them with a USB stick or a git repository.
