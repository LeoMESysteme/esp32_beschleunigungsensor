"""Shared dimensions, parts and nets of the external sensor head. Millimetres.

Board frame: origin on the stud axis, x towards the cable exit, y down as in KiCad, sensor on top.
Head frame (mechanics): same x, y = -(board y), z = 0 on the seating face of the hexagon.
"""

# --- Head ---------------------------------------------------------------------------------
STUD = 4.0            # stud length of the 080A27. ESTIMATE by eye, measure with a caliper before machining
STUD_CLEAR = 0.3      # free depth under the stud tip, so that the hexagon faces seat first
WEB = 0.8             # closed floor left between the thread hole and the pocket
THREAD_RUNOUT = 0.4   # half a pitch left incomplete at the bottom by a thread mill
THREAD_D, THREAD_PITCH, THREAD_MINOR = 4.826, 25.4 / 32, 3.97   # 10-32 UNF, minor diameter about 75 % thread
COUNTERSINK = 5.2     # 90 degree entry, keeps the first thread below the seating face
AF = 22.0             # own hexagon across flats
POCKET = 16.0
SLOT = 5.8            # cable slot, round bottom, open at the top
HEIGHT_MIN = 13.5
EDGE = 0.4            # chamfers

# --- Stack in the pocket --------------------------------------------------------------------
GLUE = 0.1            # hard epoxy under the board
PCB_D, PCB_T = 14.0, 1.0
CABLE_D = 5.6         # Binder 77 3505 0000 50706, page 2
CABLE_GAP = 0.2       # jacket above the board
JACKET_END = 4.6      # x where the jacket stops
SHIELD_BACK = 0.6     # braid cut back behind the jacket end
CORE_D = 1.25         # insulated core, NOT in the data sheet: assumed
STRAND_D = 0.65       # 32 x 0.10 mm bundle: 0.10 * sqrt(32) * 1.15
CLIP_T, CLIP_W, CLIP_X, CLIP_NECK, CLIP_TOP = 1.0, 9.0, 5.55, 5.0, 0.7   # U clip, 1.4301 sheet
PIN_D, PIN_LEN, PIN_HOLE, PIN_SLOT, PIN_DEPTH = 1.0, 4.0, 1.1, 1.4, 3.05   # two dowel pins ISO 2338 1 m6 x 4 in the pocket floor, holes in the board
PINS = {'H1': (-.95, 5.5), 'H2': (5.2, -2.4)}     # board frame. H1 is round, plated and carries the ESD path. H2 is a slot pointing at H1
# Tool that presses the board into the glue: three feet on the free rim (angles in the head frame, y up), slot for the cable
TOOL_RI, TOOL_RO, TOOL_FOOT, TOOL_BODY, TOOL_SLOT = 6.5, 7.95, 2.6, 9.0, 6.6
TOOL_FEET = ((31, 105), (168, 192), (272, 329))
TOOL_PLAY = .26       # tool in the pocket 0.10, board on its pins 0.09, hole and pin positions 0.07
CAP_X, CAP_Y, CAP_Z, CAP_WALL = 3.7, 4.2, 1.45, 0.3   # printed cap over the sensor, open at the bottom: keeps epoxy off the package
FILL_BELOW_RIM = 0.2  # potting level below the rim


def head(stud=STUD):
    """Heights that follow from the stud length: hole depth, floor, total height."""
    hole = stud + STUD_CLEAR + THREAD_RUNOUT
    floor = max(5.5, hole + WEB)
    pcb_top = floor + GLUE + PCB_T
    axis = pcb_top + CABLE_GAP + CABLE_D / 2
    height = max(HEIGHT_MIN, axis + CABLE_D / 2 + CLIP_TOP + 0.35)
    return dict(stud=stud, hole=floor - WEB, floor=floor, pcb_top=pcb_top, axis=axis, height=round(height, 2),
                stud_max=round(floor - WEB - THREAD_RUNOUT, 2))   # its end chamfer may enter the runout


# --- Cable: contact number -> (signal, wire colour in the cable, silkscreen code, carrier P4 net, carrier lead colour)
# Binder 77 3505 0000 50706-0500, page 1 (cable) and 76 6018 0111 00006-0200, page 1 (carrier socket).
CONTACTS = {
    1: ('MOSI', 'white', 'WH', 'SENSOR_1', 'brown'),
    2: ('CS', 'brown', 'BN', 'SENSOR_2', 'white'),
    3: ('SCK', 'green', 'GN', 'SENSOR_3', 'blue'),
    4: ('GND', 'yellow', 'YE', 'GND', 'black'),
    5: ('MISO', 'grey', 'GY', 'SENSOR_5', 'grey'),
    6: ('3V3', 'pink', 'PK', 'SENSOR_6', 'pink'),
}
WIRE_RGB = {'white': (.93, .93, .93), 'brown': (.36, .18, .08), 'green': (.10, .45, .16), 'yellow': (.92, .76, .08),
            'grey': (.48, .49, .50), 'pink': (.92, .42, .62), 'blue': (.08, .25, .75), 'black': (.05, .05, .05)}
# Solder pads: centre x, y; 1.5 x 1.0 mm, long side along the wire.
PAD_L, PAD_W = 1.5, 1.0
WIRE_PADS = {6: (-2.8, -5.1), 2: (-4.53, -3.6), 3: (-5.3, -2.2), 1: (-5.3, 2.2), 5: (-4.53, 3.6), 4: (-2.8, 5.1)}
