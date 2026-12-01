CREATE TABLE planets (
    name TEXT PRIMARY KEY, model TEXT NOT NULL UNIQUE, atmosphere TEXT NOT NULL,
    gases TEXT NOT NULL, celsius INTEGER, kg_m3 INTEGER NOT NULL,
    earth_days REAL NOT NULL, story TEXT NOT NULL, air_hint TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'Planet', temperature_description TEXT, temperature_hint TEXT,
    density_qualifier TEXT NOT NULL DEFAULT ''
);

INSERT INTO planets (name, model, atmosphere, gases, celsius, kg_m3, earth_days, story, air_hint) VALUES
('Mercury', 'mercury.glb', 'Thin', 'Trace gases', 167, 5429, 88,
 'At home, one end of my toolbox sat in sunlight and the other in shadow. Guess which handle burned my fingers?',
 'The gas here is so thin that its atoms hardly ever bump into each other.'),
('Venus', 'venus.glb', 'Thick', 'Carbon dioxide', 464, 5243, 224.7,
 'Back home, I waited for nightfall to fix my ship. Even in the dark, the metal was too hot to touch.',
 'The thick air is mostly carbon dioxide, which traps heat even after sunset.'),
('Mars', 'mars.glb', 'Thin', 'Carbon dioxide', -65, 3934, 687,
 'Back home, a gust erased the arrow I’d drawn in the red dust. By dusk my wheels were stiff with cold.',
 'The air is mostly carbon dioxide, and it’s much thinner than Earth’s.'),
('Jupiter', 'jupiter.glb', 'Deep', 'Hydrogen, helium', -110, 1326, 4331,
 'A ribbon of cloud slid past my cabin window. I followed it down and found more clouds underneath.',
 'Those stripes run through a deep atmosphere of hydrogen and helium.'),
('Saturn', 'saturn.glb', 'Deep', 'Hydrogen, helium', -140, 687, 10747,
 'I watched pale clouds drift beneath my ship. My scales kept telling me this huge world was lighter for its size than I’d guessed.',
 'Strong winds sweep through those pale bands of hydrogen and helium.'),
('Uranus', 'uranus.glb', 'Deep', 'Hydrogen, helium, methane', -195, 1270, 30589,
 'Back home, my window looked out over pale blue-green clouds. I filled a whole diary waiting for sunset.',
 'Methane in the air absorbs red light, giving this world its blue-green color.'),
('Neptune', 'neptune.glb', 'Deep', 'Hydrogen, helium, methane', -200, 1638, 59800,
 'Back home, I tried to follow a cloud through my telescope. The wind swept it out of sight before I could focus.',
 'There’s methane in the air, and fierce winds send the clouds racing.');

INSERT INTO planets VALUES
('Ceres', 'ceres.glb', 'Thin', 'Trace water vapor', -105, 2162, 4.61 * 365.25,
 'Back home, my wheel bumped over a patch of bright salt. A little water can escape the icy ground as vapor.',
 'A little water vapor escapes from the icy ground into space.',
 'Dwarf planet', NULL, NULL, ''),
('Pluto', 'pluto.glb', 'Thin', 'Mostly nitrogen', -225, 1853, 247.92 * 365.25,
 'At home, I skate on ice that turns straight into gas when it warms up. There’s a thin blue haze overhead.',
 'The thin air above the ice is mostly nitrogen.',
 'Dwarf planet', NULL, NULL, ''),
('Haumea', 'haumea.glb', 'Unconfirmed', 'No global air detected', NULL, 1885, 284.81 * 365.25,
 'I looked back at home through my window. That spinning ball of ice looked more like a football!',
 'Starlight winked out sharply as this world passed in front. Astronomers found no sign of a thick atmosphere.',
 'Dwarf planet', 'Water stays frozen', 'The sunlight here is so weak that water stays frozen even in daylight.', 'At most '),
('Makemake', 'makemake.glb', 'Trace', 'Methane gas detected', NULL, 2100, 307.54 * 365.25,
 'Back home, I sealed a scoop of reddish frost in a jar. Some of that ice turns to gas in my warm cabin.',
 'Astronomers spotted methane gas here. They’re still figuring out where it comes from.',
 'Dwarf planet', 'Methane stays frozen', 'It gets cold enough here for methane to freeze into frost.', 'About '),
('Eris', 'eris.glb', 'Possible', 'Gases may freeze out', NULL, 2300, 557.56 * 365.25,
 'At home, the frost shines even under that tiny Sun. A whole family tree could grow during one trip around it.',
 'When this world swings closer to the Sun, some of its frost may turn back into gas.',
 'Dwarf planet', 'About −243 to −217 °C', 'Even the warmer spots are bitterly cold. Scientists estimate about minus 243 to minus 217 degrees Celsius.', 'About ');

ALTER TABLE planets ADD COLUMN arrival_story TEXT;
UPDATE planets SET arrival_story = CASE name
WHEN 'Mercury' THEN 'My wheel got hot on a sunny rock. A little farther on, the ground lay in freezing shade.'
WHEN 'Venus' THEN 'I steered my probe into the shade to cool it down. Its little fan kept whirring under those thick clouds.'
WHEN 'Mars' THEN 'I tried flying my kite in the rusty dust. The wind turned my boots red but barely lifted the kite.'
WHEN 'Jupiter' THEN 'I lowered a probe between two stripes of cloud. The deeper it sank, the harder the gas pressed on it.'
WHEN 'Saturn' THEN 'A curved shadow stretches across the pale clouds below me. For such a big world, this place is made of surprisingly light stuff.'
WHEN 'Uranus' THEN 'The pole below me is tipped toward the Sun. I keep checking my camera, but daylight just goes on and on.'
WHEN 'Neptune' THEN 'I aimed my camera at a bright cloud on a blue world. The wind whisked it away before I got the shot.'
WHEN 'Ceres' THEN 'I scooped up a white patch on a cold crater floor. My scanner says it’s salt!'
WHEN 'Pluto' THEN 'I skated across a pale frozen plain. At the ridge, I spotted a thin blue haze against the dark sky.'
WHEN 'Haumea' THEN 'I set my camera on the ice to sketch a star. This world spins so fast the star slipped out of view.'
WHEN 'Makemake' THEN 'I brushed reddish dust off a patch of frost. The stuff in my scoop would be a gas back on Earth.'
WHEN 'Eris' THEN 'The Sun looks tiny above my boots. It’s so cold here that even gases can freeze onto the ground.'
END;
