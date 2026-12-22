# Mini Pupper 2 with ROS 2 Jazzy: lab manual

A short guide to the Mini Pupper 2 setup and the person-follower application built for it.

## What this is

The Mini Pupper 2 is a small four-legged robot (Raspberry Pi CM4, 12 servos, IMU, camera). It runs Ubuntu 24.04 and ROS 2 Jazzy with MangDang's `mini_pupper_ros` software (branch `ros2-jazzy`).

On top of that we built a **person follower**: the robot sees a person, turns toward them and walks after them, stopping at about 1 m.

The work is split between the two machines:

```
ROBOT (Raspberry Pi)                          LAPTOP (Ubuntu 24.04, ROS 2 Jazzy)
camera -> JPEG frames, ~10 KB, ~30 fps  ----> person_follower.py
                                               YOLO11n person detection (~8 ms a frame)
walking gait, timed on the robot        <---- speed commands (/cmd_vel), 10 Hz
```

The robot only streams compressed video and runs the walking gait. All detection and decisions run on the laptop. Only small messages cross the Wi-Fi, so the robot walks smoothly even on an ordinary network.

## The files

| File | What it is for |
|---|---|
| `LAB_MANUAL.md` | This guide. |
| `DEMO_RUNBOOK.md` | Every command in order: laptop install, Gazebo simulation, person follower on the robot. **Start here to run it.** |
| `person_follower.py` | The person-follower application (runs on the laptop). |
| `mini_pupper_live.rviz` | RViz layout, opened automatically by the follower: 3D robot model that moves with the real legs, a marker where the person is, and the annotated camera image. |
| `archive/BRINGUP.md` | Full engineering record: every command that worked, measurements, and a troubleshooting log. |
| `archive/` (other files) | Earlier setup notes, the red-object follower (not proven), and the original lab documentation (.docx). Paths inside the archived notes still point to the old top-level location. |

## What you need

- A laptop with **Ubuntu 24.04** and **ROS 2 Jazzy** (a Humble/22.04 machine cannot talk to this robot).
- The robot, charged, and its stand.
- One Wi-Fi network for both (a phone hotspot is the most reliable; many university networks block ROS 2 discovery).
- The robot's login (user `ubuntu`); ask the robot's owner for the password.

## How to run it (short version)

Full commands are in `DEMO_RUNBOOK.md`.

1. **Laptop, once:** install ROS 2 Jazzy, build the `mini_pupper_ros` workspace (`ros2-jazzy` branch), install `onnxruntime`, set `ROBOT_MODEL=mini_pupper_2` and `ROS_DOMAIN_ID=42` in `~/.bashrc`.
2. **Robot terminal 1:** stop the built-in walking service (`sudo systemctl stop robot web-controller joystick`), start the camera node with JPEG quality 60.
3. **Robot terminal 2:** `ros2 launch mini_pupper_bringup bringup.launch.py`.
4. **Laptop:** `python3 person_follower.py` (dry run, shows what it sees), then `python3 person_follower.py --ros-args -p drive:=true`.

No robot available? Run the Gazebo simulation with keyboard control (`DEMO_RUNBOOK.md` Part 2).

## Safety

- The legs energize as soon as bringup starts. Put the robot on its stand first and keep fingers away from the legs.
- Test walking on the floor, never on a table.
- The follower is a **dry run by default**. It only moves the robot with `drive:=true`, at most 0.15 m/s.
- It stops by itself when it loses the person for 0.5 s, when the video stops or lags, and on **Ctrl+C**.
- The battery lasts about 30 minutes in use; the robot switches itself off when it is empty. Charge it switched off, until the LED is green.
- Run only one thing that drives the robot at a time (follower, keyboard teleop, Gazebo or MangDang's tracking demo).

## What has been tested (2026-12-22)

| | Status |
|---|---|
| Laptop build and Gazebo simulation with keyboard | worked |
| Robot bringup, keyboard drive, RViz model following the real legs | worked |
| JPEG camera stream: 10 KB a frame, 23x less data than raw video | measured |
| Person follower: 17 to 30 fps, about 8 ms detection, robot turned toward and followed the person | worked |
| Person marker and annotated image in RViz, RViz starting with the follower | worked (2026-12-23) |
| Legs moving in RViz while the robot runs the camera | **known issue**: can freeze (driver bug, see below) |
| MangDang's own tracking demo (`mini_pupper_tracking`) | works but laggy, and only turns |
| Red-object follower | not proven |
| Mapping and navigation | not possible: this robot has no LiDAR |

## Common problems

| Symptom | Cause and fix |
|---|---|
| Laptop sees no robot topics | Different networks, wrong `ROS_DOMAIN_ID`, or the network blocks multicast. Use a hotspot; open robot terminals after `.bashrc` is set. |
| Bringup error `No such file or directory: 'xacro'` | On the robot: `sudo apt update && sudo NEEDRESTART_MODE=l apt install -y ros-jazzy-xacro ros-jazzy-joint-state-publisher python3-transforms3d` (already done on this robot). |
| LiDAR error at bringup | Normal: no LiDAR is fitted. |
| SSH freezes after `apt install` on the robot | Use `sudo NEEDRESTART_MODE=l apt install ...`, otherwise apt restarts the Wi-Fi service. |
| Video laggy | Make sure the robot sends JPEG (`/image_raw/compressed` exists) and nothing subscribes to raw `/image_raw` over Wi-Fi. |
| Robot only turns, never walks | It walks only while the person is farther than about 1.2 m. |
| Robot walks but its legs are frozen in RViz | Bug in MangDang's servo driver: after one slow servo read, replies get paired with the wrong request and `/joint_states` stops updating (`Invalid get_position response` in the robot's ros2_control log). Walking is unaffected; restarting bringup clears it for a while. Fix described in `archive/BRINGUP.md`, not applied. |

## Credits

- Robot software (bringup, walking gait, simulation): MangDang, [mini_pupper_ros](https://github.com/mangdangroboticsclub/mini_pupper_ros), Apache-2.0.
- Person detection model: Ultralytics YOLO11n (the ONNX file bundled in `mini_pupper_tracking`).
- `person_follower.py`, `red_follower.py`, the RViz layout and these documents: written for this project.
