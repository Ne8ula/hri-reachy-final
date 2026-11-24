# ASTROBOT star skin for Reachy Mini

Print one of each of the six STLs at 100% in millimetres. This design replaces the four stock outer shell pieces. It requires opening the robot and transferring the existing fittings. The original microphone cover, optics, antennas, linkage and fixed foot are reused. Match the internal features and connector locations to your particular kit before taking it apart.

| Part | Suggested finish | Function |
|---|---|---|
| 01 Helmet front | Ivory, graphite around lenses, orange raised brow | Stock optical openings and screw locations, plus the crown socket |
| 02 Helmet rear | Ivory | Stock antenna and microphone interfaces |
| 03 Star | Yellow | Rounded five-point star with integral dovetail, 38 mm wide and 5.8 mm thick through the face |
| 04 Body upper | Ivory, orange orbital emblem | Torso cover with integrated chest rail |
| 05 Body lower | Ivory, orange in recessed waist stripe | Lower rotating cover above the fixed foot |
| 06 Chest panel | Graphite with painted lettering and status marks | Raised ASTROBOT lettering, three status marks and a rear dovetail |

## Dimensions and fit

I traced four sections through Pollen's Christmas tree base STLs, taking the first intersection from the cavity centre towards the front and rear. The resulting internal depths were **144.21, 155.11, 153.12 and 143.73 mm** at native vertical coordinates −200, −170, −140 and −110 mm. The 283.28 mm width of the outer branches measures the costume. An internal depth near 155 mm is a much better estimate of the torso diameter. The 157.03 mm outside width of the tree head similarly bounds the mounting area without giving the bare head width. [Christmas Tree Skin meshes and construction notes](https://github.com/pollen-robotics/reachy-mini-skins/tree/main/Christmas_Tree_Skin)

I used the installed Reachy Mini 1.10.0 MJCF mesh assets for the screw locations and mating profiles. The combined stock head front, rear and microphone cover span **150.00 mm wide × 93.03 mm deep × 93.50 mm high**. The stock body spans **155.00 mm** at its widest section. Pollen's drawing shows **300 mm from base to crown plus 140 mm above the crown** in the upright extended pose. Head height and antenna projection vary with pose. [Manufacturer's drawing](https://github.com/pollen-robotics/reachy_mini/blob/main/docs/assets/reachy_mini_dimensions.png)

At the intended mounting locations the underlying SDK shell measures about **2.58 mm at the helmet crown** and **2.75 mm at the upper chest**, measured on-axis between triangle intersections. These are local samples. The crown socket adds material outside the wall. Its 25 × 13 mm saddle captures a 17.8 mm long key with a 7.6 mm wide root. The CAD dovetail clearance is 0.22 mm per side on the star and 0.23 mm on the panel. Printed fit varies with extrusion calibration.

## Printing and assembly

1. Start with the star and front helmet. For a quick fit check, use your slicer's cut tool to print just the crown socket and the bottom of the star key before committing to a full set. Use a calibrated 0.4 mm nozzle, 0.20 mm layers and four perimeters as a starting point. Give the screw and rail regions solid infill. Print in PETG or another material you have already calibrated for small mechanical fits.
2. The head halves are posed with the mating side toward the bed, the torso pieces upright, and the star and badge on their broad sides. Inspect the sliced ledges, interior bosses and dovetail channels. Use removable supports where needed. Keep supports accessible and clean out the rails and screw pilots. The broad star face sits slightly above its projecting rail in the supplied orientation.
3. Dry-fit the star by sliding its key into the open end of the crown socket. Align the pilot holes. Install **one M2 × 6 mm pan-head thread-forming screw for plastic** through the 2.2 mm clearance hole into the 1.6 mm pilot in the key. The dovetail resists pull-off and the screw blocks sideways release. Tighten by hand just until seated. For a hardware-free permanent mount, use a small amount of material-compatible adhesive in the dovetail instead, off the robot. Confirm retention before mounting the helmet.
4. Slide the chest plate over its rail from the open side. Once the fit is smooth, use a small spot of material-compatible adhesive at the stop and let it cure off the robot. The dovetail carries the outward load and the adhesive prevents sideways drift.
5. Dry-fit each empty shell pair. Check the locating edges, boss alignment and hardware depth against the original parts. The SDK triangulation contains small local mating-surface overlaps, totalling **17.35 mm³ at the head seam and 3.54 mm³ at the torso seam**. The same overlaps are present in the original model. Check for high spots before fitting electronics. A seam that needs screw force to close needs adjustment.
6. Power down, disconnect power, and use the manufacturer's assembly guide for your robot variant to transfer fittings, routing cables in their original paths. Reuse the original screws and inserts at the corresponding locations. Keep the moving head, rotating torso and stationary foot independent. Check wake, slow head movements, each antenna and sleep under supervision before running a full mission. The project checks did not measure printed retention, servo load, camera field of view or hardware clearances. [Manufacturer's assembly guide](https://huggingface.co/docs/reachy_mini/en/platforms/reachy_mini/get_started)

## Verification

All six exported binary STLs were reloaded and checked for a single connected shell, watertightness, consistent winding and positive volume. Both sliding accessories cleared their insertion paths at 0.5 mm sample intervals. A full geometric rotation of each antenna with a 2 mm radial profile allowance cleared the added head geometry, including the star screw.

The offline MuJoCo check sampled 100 frames across sleep, wake, the five ASTROBOT speech gesture targets, a pulse and return. It tested added head geometry against the torso, the stock head against the new chest details, and antenna envelopes against both additions. Maximum new intersection volume was zero in those samples. These checks used stock kinematics and inertias. Added head plastic volume is approximately **6.17 cm³**, or **7.7 g** at 1.24 g/cm³ solid equivalent before hardware. Physical fit, all possible poses, actual print mass and pull-out strength remain unverified.

## Attribution

Shell geometry is adapted from Pollen Robotics' Reachy Mini hardware design files in the Reachy Mini SDK 1.10.0. ASTROBOT modifications include the keyed crown and star, brow, waist stripe, emblem and chest module. Hardware design licensing follows Pollen's Creative Commons attribution, noncommercial and share-alike terms. [Reachy Mini project and hardware licensing](https://github.com/pollen-robotics/reachy_mini)
