# Mini Pupper 2: ROS 2 Jazzy person follower

The Mini Pupper 2 streams JPEG video; a laptop with ROS 2 Jazzy detects people with YOLO11n and sends back speed commands, so the robot turns toward a person and follows them.

| File | Use |
|---|---|
| [LAB_MANUAL.md](LAB_MANUAL.md) | Short guide: what it is, safety, what was tested, common problems. |
| [DEMO_RUNBOOK.md](DEMO_RUNBOOK.md) | Every command: new laptop install, Gazebo simulation, person follower on the robot. |
| [person_follower.py](person_follower.py) | The person-follower application (runs on the laptop). |
| [mini_pupper_live.rviz](mini_pupper_live.rviz) | RViz layout (opened by the follower): live robot model, person marker, annotated camera image. |
| [archive/](archive/) | Full engineering record, earlier setup notes, the red-object follower, lab documentation (.docx). |
