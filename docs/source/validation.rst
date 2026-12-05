Experimental Validation, Telemetry Plots & Video
================================================

Simulation Video (URSim + Real-Time RTDE)
-----------------------------------------

Recorded execution of **Recipe #3** (``3x2x2``, fixed pitch ``100x110 mm``,
serpentine sweep with 90° structural interlocking on Layer 2), demonstrating live
tuning of the global *speed slider* (``100% -> 90%``), vertical clearance
``folga_z`` (``0.060 -> 0.080 m``), and ``PAUSE`` / ``RESUME`` commands from the
external Python CLI:

.. raw:: html

   <video width="100%" controls controlsList="nodownload" disablePictureInPicture oncontextmenu="return false;" poster="palletizer_preview.png" style="border-radius: 6px; border: 1px solid #ddd;">
     <source src="palletizer_demo.mp4" type="video/mp4">
     Your browser does not support embedded HTML5 video playback.
   </video>

RTDE Telemetry Plots (300 DPI)
------------------------------

All plots below are generated automatically by ``scripts/plot_telemetry.py`` from
real telemetry CSV logs recorded in ``data/palletizer_*.csv``.

3D Cartesian TCP Trajectory and Top-Down (X, Y) Projection
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. figure:: ../../figures/fig1_tcp_trajectory_3d.png
   :alt: 3D TCP trajectory and top-down XY projection
   :width: 100%
   :align: center

   3D Cartesian TCP path distinguishing transit moves from active vacuum transport,
   paired with an equal-aspect (X, Y) top view highlighting the pick station and
   multi-layer placement grid.

Real-Time RTDE Parameter Updates and State Machine
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. figure:: ../../figures/fig2_realtime_parameters_states.png
   :alt: Real-time RTDE parameters and state machine transitions
   :width: 100%
   :align: center

   Time evolution of :math:`Z(t)`, vacuum gripper actuation (``DO[0]``), live updates
   to ``vel_l``, ``folga_z``, and ``speed_slider``, box completion progress, and
   URScript state machine transitions.

Cycle Time per Box and RTDE Communication Integrity
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. figure:: ../../figures/fig3_cycle_times_heartbeat.png
   :alt: Cycle time per box and RTDE heartbeat integrity
   :width: 100%
   :align: center

   Pick-and-place cycle duration grouped by pallet layer alongside the linear
   progression of the URScript RTDE thread ``heartbeat`` (~125 Hz).
