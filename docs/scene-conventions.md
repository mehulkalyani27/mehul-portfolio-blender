# Scene conventions

How `blend/storefront.blend` is organised, and which names the website relies on. This is the only place where they are written down.

## Units and directions

- Metres, 1 unit = 1 m. Objects in the building have a scale of 1.
- The front of the shop, and of every product, is **−Y** in Blender. It becomes **+Z** in three.js. Blender's Z (up) becomes Y.
- The front faces south in the real-world sense: the website's sun follows it.

## Collections

| Collection | Contents | Exported |
|---|---|---|
| `Storefront` | The building and everything built for it, one collection per area | yes |
| `Storefront/Light_Positions` | `Lamp_*` and `Marker_*`: where light falls | yes |
| `Storefront/Interaction_Targets` | `Hit_*` tap boxes; hidden in Blender, the export shows them | yes |
| `Slots` | Empties where products stand | yes |
| `Products` | One `Product_<slug>` per placed product. **Move, turn and scale these** | yes |
| `Product_Library` | One `Model_<slug>` per model, at its real size, switched off in the Outliner | through its products |
| `Stage` | Camera, sun and backdrop for previews in Blender | no |
| `Placeholders` | Empty | |

A product is a chain: slot → `Product_<slug>` → shows `Model_<slug>`. Change `Product_<slug>` to arrange one, the slot to move the place, and `Model_<slug>` only if the model itself is wrong.

## Names

- **Slug:** lower case with hyphens, such as `hand-watch`. The same slug names the file in `assets/models/`, the entry in `assets/models.json`, `Model_`, `Product_` and every part: `hand-watch_Hand_Hour`.
- **Building parts:** `Area_Part`, such as `VM_Lift` or `Shop_Door`. `VM_` is the vending machine.
- **Slots:** `Shop_Slot_1`–`8` (from the front: 1–4 left window, 5–8 right, top row first), `VM_Slot_1`–`6`, `Office_Slot_<item>`, `Balcony_Slot_<item>`. A slot's scale stays 1.
- **Glowing materials:** `Glow_<Part>`. **Lamps:** `Lamp_<Place>`. **Tap boxes:** `Hit_<Target>`.
- Letters, numbers, hyphens and underscores only. No `.001`: three.js drops the dot.
- **A name the website uses is a contract.** Changing it is a breaking change in both repositories.

## Properties the website reads

Custom properties are exported as `userData`.

| Property | Meaning |
|---|---|
| `role` | What the part is (`screen`, `payment_light`, `fan`, `slot`, …). A part that changes at runtime needs one |
| `axis` | The three.js axis a moving part turns about or slides along |
| `travel`, `open_deg`, `close_deg`, `closed_deg`, `press_deg`, `swing_deg`, `lift_m`, `slide_down` | How far it moves |
| `scale_low`, `length` | The coffee: how wide the fill is at the bottom of the cup, and how long the stream is at full size |
| `spin` | Direction of a propeller, 1 or −1 |
| `glow_color`, `glow_strength` | Suggested glow. Every `Glow_*` material is dark in the file |
| `light_type`, `light_color`, `light_strength`, `light_cone_deg`, `light_soft`, `light_size` | On `Lamp_*` and `Marker_*` |
| `texture_px`, `size_m`, `face_m`, `page_m`, `aspect` | Size of the picture, or of the surface it lies on |
| `product_light` | On `VM_Machine`: how strongly the cabinet lights its products |
| `target`, `level` | On `Hit_*`: what reacts, and whether from afar (1) or close up (2) |
| `raycast: false` | Glass that must not catch a tap |

**The export joins what stands still.** A part keeps its own node, name and pivot only if it has an `axis`, a moving `role`, or is listed under `moving_parts` in `assets/models.json`. The exact rule is at the top of `build-storefront.mjs` in the website.

## Light

- **No light in the model is used directly.** The website works out the light of all `Lamp_*` and glowing parts ahead of time (`npm run build:light`). A lamp's place, direction (local −Z), cone and colour come from here, its strength from `data/lightSources.ts` there. A new kind of lamp needs an entry there.
- `Marker_*` are positions without a lamp. The website doesn't read them yet.
- The vending cabinet's own light is a picture, `VM_Cabinet_Light`, calculated once and used as the emission of `Vending_Interior` and `VM_Packaging`. Moving the cabinet's walls or boxes means calculating it again.

## Materials

- Only plain glTF materials: one Principled BSDF, image textures through UV maps. Procedural nodes turn into one flat colour on export. No true glass refraction and no clear coat, because both need a slower shader.
- Reuse what is there: `Plaster_Limestone` (walls), `Plaster_Ivory` (edges, steps), `Powder_Graphite` (frames, railing), `Timber`, `Timber_Light`, `Timber_Walnut`, `Metal_Champagne` (small trims), `Plaster_Sage` (behind the shelves), `Roof_Metal`, `Base_Basalt`.
- Texture sides are multiples of 4, at most 1024 px. Pack them, and keep the source in `assets/textures/`.

## Parts the website runs today

| Object | Material | Behaviour | Three.js controls |
|---|---|---|---|
| `Coffee_Display` | `Glow_Coffee_Display` | Coffee menu | `emissiveMap` (canvas 924 x 1024), brightness, power |
| `Charger_Display` | `Glow_Charger_Display` | Charging screen | canvas 792 x 1024, brightness, power |
| `Monitor_Screen` | `Glow_Monitor_Screen` | Desktop or video | canvas 2048 x 860, brightness, power |
| `VM_Touchscreen` | `Glow_VM_Touchscreen` | Product choice and payment | canvas 872 x 1536, brightness, power |
| `Inverter_Display` | `Glow_Inverter_Display` | Solar, use and status figures | canvas 1024 x 632, brightness, power |
| `Coffee_/Charger_/Inverter_Display_Icon` | `Glow_*_Display_Icon` | Resting symbol | `visible = false` once the screen has content |
| `Coffee_/Charger_Card_Rim`, `VM_Card_Light` | `Glow_<object>` | Payment state (`state`: idle, waiting, paid, declined) | glow colour, strength, pulse |
| `Coffee_/Charger_Card_Wave`, `VM_Card_Icon` | `Glow_<object>` | Contactless symbol, white by day | glow strength |
| `Showcase_Led_1`-`8` | `Glow_Showcase_Led` (shared) | Strip above window place 1-8 (`slot`) | glow; clone the material to dim one place |
| `VM_Slot_Light_1`-`6` | `Glow_VM_Slot_Light` (shared) | Strip above product 1-6 (`slot`) | glow, the same for all six |
| `VM_Side_Light_Left/Right` | `Glow_VM_Side_Light` | Cabinet light | glow |
| `VM_Interior`, `VM_Back_Panel`, `VM_Stock_*` | `Vending_Interior`, `VM_Packaging` | Cabinet light, stored in the picture `VM_Cabinet_Light` | `emissiveIntensity`, 1 at rest |
| `VM_Lift`, `VM_Flap` | `Metal_Aluminium`; `Shadow_Black`, `Bronze` | Dispensing, as a small movement only; products never move | height within `travel`; turn towards `open_deg` |
| `Coffee_Cup`, `Coffee_Cup_Fill`, `Coffee_Stream`, `Coffee_Nozzle_Tip` | `Paper_Cup`, `Coffee`, `Coffee_Stream`, `Metal_Graphite` | Making a coffee: the stream starts at the nozzle tip and the hollow cup fills | fill: height within `travel`, scale from `scale_low` to 1; stream: scale y = distance ÷ `length`; both colours |
| `VM_Led_Ready/_Payment/_Dispense` | `Glow_<object>` | Machine status | glow |
| `Inverter_Led_Solar/_Grid/_Fault/_Charging` | `Glow_<object>` | Status (`signal`, `state`) | glow; Fault is off by default |
| `Inverter_Flow` | `Glow_Inverter_Flow` | Ten arrows, UV u runs 0-1 along them | small moving `emissiveMap`, colour, `direction` |
| `Door_Sign_Swing` > `Door_Sign_Twist` | none | Flip: swing in 54 deg about x, turn 0 to 180 deg about y, swing back | rotation, `state` |
| `Door_Sign` | `Door_Sign_Front`, `Door_Sign_Back` | The dark boards behind the tubes | `emissiveMap` per face: the light of the tubes on it |
| `Door_Sign_Neon_Open`, `_Closed` | `Glow_Door_Open`, `Glow_Door_Closed` | OPEN in green on the front, CLOSED in red on the back, each with its border | glow |
| `AC_Fan_Blades_1`, `_2` | `Plastic_Grey` | Spin | turn about z |
| `Name_Tube`, `Name_Halo` | `Glow_Name_Tube`, `Glow_Name_Halo` | Neon name, written on like handwriting | glow, reveal along UV u |
| `Avengers_Emblem` | `Glow_Avengers_Light` | Roof emblem, its golden lines | glow |
| `Avengers_Halo` | `Glow_Avengers_Halo` | A sheet inside the emblem that sticks out 3.5 mm all round, violet | glow |
| `fpv-drone_Neon` | `fpv-drone_Glow_Neon` | Light strips along the drone's plates, arms and motors, UV u runs from the core (0) to the motors (1) | small moving `emissiveMap` with the colours |

Also in use:

- **`Office_Door`** opens for the camera on the way in; it turns about y to `open_deg`.
- **Printer board:** `Printer_Gantry` moves up and down, `Printer_Head` slides along it, `Printer_Print` is the lettering in one closed piece and is clipped at the nozzle. `Printer_Tube` follows with the shape keys `Head_X` and `Head_Z`, in metres.
- **FPV drone and deck:** `fpv-drone_Propeller_LF/RF/LB/RB`, `fpv-drone_Glow_Nav`, `fpv-drone_Glow_Status`, `fpv-drone_Glow_Neon`, `Charging_Deck_Ring`, `_Charge` and `_Battery`. On the battery, the UV map has six cells: five steps and the bolt.
- **Neon name:** on `Name_Tube`, u runs from 0 to 1 the way a pen writes, the dot of the i last. On `Name_Halo` it runs from left to right.
- **`Credits_Letter`** on the back wall, below the air conditioning units: the clip opens (`open_deg`), `Credits_Page_Middle` slides down (`slide_down`) and away from the wall (`travel`), then the top and bottom pages unfold (`unfold_order`, `closed_deg` to `open_deg`). The website writes the credits on `Credits_Inside` and "Thank you" on `Credits_Front`, both plain paper here. The bottom page swings between the sheet and the wall, so `travel` can't be less than its height.
- **Tap boxes:** `Hit_Vending`, `Hit_Coffee`, `Hit_Charger`, `Hit_Vending_Pay`, `Hit_Coffee_Pay`, `Hit_Credits`, and `Hit_AC_1` and `Hit_AC_2`: a tap on a unit in front of the letter isn't one on the letter.
- **Walls the camera and hidden rooms are measured from:** `Shop_Walls`, `Office_Walls`, `VM_Machine`.

## Prepared, not used by the website yet

Named, separate and ready, so don't join or delete them.

| Object | Material | Behaviour | Three.js controls |
|---|---|---|---|
| `macbook_Screen` | `macbook_Glow_Screen` | Laptop content | map, brightness |
| `VM_Stock_1`-`6` | `VM_Packaging` (shared, vertex colours) | Spare boxes behind product 1-6 | `visible` when sold out |
| `Photo_1`-`6` > `Photo_Picture_1`-`6` | `Photo_Picture_1`-`6` | Personal photos, tap to view | `map` (UV 0-1, see `texture_px`), position and scale of `Photo_n` |
| `Certificate_1`-`4` > `Certificate_Sheet_1`-`4` | `Certificate_Sheet_1`-`4` | Certificates, tap to view | `map`, position and scale |
| `Shop_Door`, `Cupboard_Door_Left/Right` | `Shop_Door_*` parts; `Cabinet_Blue_Grey` | Open and close | turn about y to `open_deg` |
| `Storage_Drawer_1`, `_2` | `Cabinet_Blue_Grey` | Pull out | slide along z within `travel` |
| `Desk_Lift`, `Desk_Leg_Mid`, `Desk_Power_Cable`, `Desk_Button_Up/_Down` | `Metal_Graphite`, `Rubber_Black`, `Metal_Space_Grey` | Standing desk; everything on it rides along | height within `travel`; the middle leg moves half as far (`share`); the cable stretches in y |
| `Desk_Control_Display` | `Glow_Desk_Control_Display` | Desk height | canvas 120 x 40 |
| `Chair_Swivel` > `Chair_Recline` | none (parents) | Turn, raise, lean back | turn about y; height within `travel`; lean about x to `recline_deg` |
| `Solar_Cells` | `Solar_Cell` | Highlight when the panels are chosen | colour |
| `Brand_Logo`, `Brand_Logo_Halo` | `Brand_*` | ShowBytes logo behind the door | glow |
| `drone_Propeller_*`, `hand-watch_Hand_*`, `wall-clock_Hand_*_Pivot` | product materials | Spin; show the real time | turn about y; about z |
| `macbook_Lid`, `airpods-pro_Lid_Pivot`, `airpods-pro_Earbuds_Pivot`, `stanley_Lid` | product materials | Open and close | turn about x (`close_deg`, `open_deg`); lift by `lift_m` along y |
| `mouse_Wheel`, `mouse_Button_Left/_Right`, `keyboard_Keys` | product materials | Small reactions | turn about x (`press_deg`) |

- **Drone navigation:** `fpv-drone_Camera_View` (the lens; `hide_model` means hide the drone while looking through it), `Charging_Deck_Landing_Point`, `Charging_Deck_Takeoff_Point`, `Hit_Drone`.
- **Tap boxes:** `Hit_Avengers`, `Hit_Charger_Pay`, `Hit_Desk`, `Hit_Door_Sign`, `Hit_Inverter`, `Hit_Monitor`, `Hit_Name_Sign`, `Hit_Office_Door`, `Hit_Printer`.
- **`Shop_Door`** opens outwards only: inwards, its rounded corner hits the frame.

## Decided for this scene

- The shop behind the door stays empty: floor, plain walls, ceiling, and the wooden wall with the ShowBytes logo.
- The name sign stays the strongest light. Orange belongs to the printer board only.
- No MK branding on the drone or its deck.
