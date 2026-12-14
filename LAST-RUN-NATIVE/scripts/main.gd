extends Node3D

const PLAYER_SCRIPT = preload("res://scripts/player.gd")
const CAR_SCRIPT = preload("res://scripts/car.gd")
const POLICE_SCRIPT = preload("res://scripts/police.gd")
var player
var car
var police_units: Array = []
var hud: CanvasLayer
var wanted := 0
var mission_stage := 0
var mission_time := 0.0
var message := "Find the blue coupe. Get in and reach the marina."
var message_time := 8.0
var rng := RandomNumberGenerator.new()

func _ready():
    rng.randomize()
    _setup_environment()
    _build_city()
    car = CharacterBody3D.new()
    car.set_script(CAR_SCRIPT)
    car.position = Vector3(0, 0.15, 7)
    add_child(car)
    player = CharacterBody3D.new()
    player.set_script(PLAYER_SCRIPT)
    player.position = Vector3(3, 0.1, 9)
    add_child(player)
    player.game = self
    car.game = self
    _spawn_mission_marker()
    _make_hud()
    Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func _unhandled_input(event):
    if event is InputEventKey and event.pressed and event.keycode == KEY_ESCAPE:
        Input.mouse_mode = Input.MOUSE_MODE_VISIBLE if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED else Input.MOUSE_MODE_CAPTURED

func _process(delta):
    mission_time += delta
    if message_time > 0: message_time -= delta
    for p in police_units:
        if is_instance_valid(p): p.target = car if car.driven else player
    if hud and is_instance_valid(hud.root): hud.root.queue_redraw()

func raise_wanted(amount := 1):
    wanted = clampi(wanted + amount, 0, 5)
    message = "POLICE ALERT — lose the pursuit!"
    message_time = 4.0
    _ensure_police()

func _ensure_police():
    while police_units.size() < wanted:
        var cop = CharacterBody3D.new()
        cop.set_script(POLICE_SCRIPT)
        add_child(cop)
        cop.position = Vector3(rng.randf_range(-35,35), 0, rng.randf_range(-35,35))
        cop.target = car if car.driven else player
        police_units.append(cop)

func set_message(text: String, duration := 4.0):
    message = text
    message_time = duration

func mission_complete():
    mission_stage += 1
    if mission_stage == 1:
        set_message("DELIVERY COMPLETE — A new job is waiting downtown.", 7)
        _move_marker(Vector3(-42, 0.15, -38))
    elif mission_stage == 2:
        set_message("JOB COMPLETE — You're building a reputation. Free roam unlocked.", 8)
        if is_instance_valid(marker): marker.queue_free()

var marker: MeshInstance3D
func _spawn_mission_marker():
    marker = MeshInstance3D.new()
    var mesh = CylinderMesh.new()
    mesh.top_radius = 1.6
    mesh.bottom_radius = 1.6
    mesh.height = 0.16
    marker.mesh = mesh
    var mat = StandardMaterial3D.new()
    mat.albedo_color = Color(0.05, 0.72, 1.0, 0.55)
    mat.emission_enabled = true
    mat.emission = Color(0.02, 0.35, 1.0)
    mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    marker.material_override = mat
    marker.position = Vector3(0, 0.12, -48)
    add_child(marker)

func _move_marker(pos: Vector3):
    if is_instance_valid(marker): marker.position = pos

func _physics_process(_delta):
    if is_instance_valid(marker):
        marker.position.y = 0.12 + sin(mission_time * 2.5) * 0.12
        var actor = car if car.driven else player
        if actor.global_position.distance_to(marker.global_position) < 4.5:
            mission_complete()

func _setup_environment():
    var world = WorldEnvironment.new()
    var env = Environment.new()
    env.background_mode = Environment.BG_SKY
    var sky = Sky.new()
    var sky_mat = ProceduralSkyMaterial.new()
    sky_mat.sky_top_color = Color(0.025,0.06,0.14)
    sky_mat.sky_horizon_color = Color(0.55,0.27,0.22)
    sky_mat.ground_bottom_color = Color(0.025,0.035,0.05)
    sky_mat.ground_horizon_color = Color(0.18,0.12,0.12)
    sky.sky_material = sky_mat
    env.sky = sky
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color(0.48,0.53,0.7)
    env.ambient_light_energy = 0.55
    env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
    world.environment = env
    add_child(world)
    var sun = DirectionalLight3D.new()
    sun.rotation_degrees = Vector3(-48,-28,0)
    sun.light_color = Color(1.0,0.72,0.55)
    sun.light_energy = 1.15
    sun.shadow_enabled = true
    add_child(sun)

func _mat(color: Color, rough := 0.82, metal := 0.0) -> StandardMaterial3D:
    var m = StandardMaterial3D.new()
    m.albedo_color = color
    m.roughness = rough
    m.metallic = metal
    return m

func _box(parent: Node3D, size: Vector3, pos: Vector3, mat: Material, collision := true):
    var body = StaticBody3D.new() if collision else Node3D.new()
    body.position = pos
    parent.add_child(body)
    var mesh = MeshInstance3D.new()
    var box = BoxMesh.new()
    box.size = size
    mesh.mesh = box
    mesh.material_override = mat
    body.add_child(mesh)
    if collision:
        var shape = CollisionShape3D.new()
        var s = BoxShape3D.new()
        s.size = size
        shape.shape = s
        body.add_child(shape)
    return body

func _build_city():
    var asphalt = _mat(Color(0.055,0.065,0.078),0.95)
    var sidewalk = _mat(Color(0.30,0.31,0.32))
    var concrete = _mat(Color(0.36,0.38,0.40))
    var glass = _mat(Color(0.055,0.13,0.20),0.24,0.65)
    var cream = _mat(Color(0.56,0.48,0.38))
    var brick = _mat(Color(0.32,0.19,0.16))
    var pale = _mat(Color(0.52,0.55,0.53))
    _box(self,Vector3(190,0.4,190),Vector3(0,-0.35,0),_mat(Color(0.12,0.19,0.16)))
    for z in [-60,-30,0,30,60]:
        _box(self,Vector3(190,0.12,12),Vector3(0,-0.08,z),asphalt,false)
        _box(self,Vector3(190,0.18,1.3),Vector3(0,0.02,z-6.7),sidewalk)
        _box(self,Vector3(190,0.18,1.3),Vector3(0,0.02,z+6.7),sidewalk)
    for x in [-60,-30,0,30,60]:
        _box(self,Vector3(12,0.12,190),Vector3(x,-0.08,0),asphalt,false)
        _box(self,Vector3(1.3,0.18,190),Vector3(x-6.7,0.02,0),sidewalk)
        _box(self,Vector3(1.3,0.18,190),Vector3(x+6.7,0.02,0),sidewalk)
    var line_mat = _mat(Color(0.78,0.72,0.55),0.8)
    for z in [-60,-30,0,30,60]:
        for x in range(-90,91,12): _box(self,Vector3(5,0.025,0.13),Vector3(x,0.005,z),line_mat,false)
    for x in [-60,-30,0,30,60]:
        for z in range(-90,91,12): _box(self,Vector3(0.13,0.025,5),Vector3(x,0.005,z),line_mat,false)
    var palettes = [cream,brick,pale,concrete]
    for x in range(-2,3):
        for z in range(-2,3):
            if abs(x) <= 1 and abs(z) <= 1: continue
            var cx = x*30 + 15
            var cz = z*30 + 15
            var h = rng.randf_range(12,34)
            var w = rng.randf_range(10,17)
            var d = rng.randf_range(10,17)
            var base = palettes[rng.randi_range(0,palettes.size()-1)]
            _box(self,Vector3(w,h,d),Vector3(cx,h/2,cz),base)
            var floors = int(h/3.2)
            for f in range(floors):
                for j in range(max(2,int(w/3.0))):
                    var wx = cx - w/2 + 1.7 + j*3.0
                    var wy = 2.0 + f*3.0
                    _box(self,Vector3(1.45,1.55,0.10),Vector3(wx,wy,cz-d/2-0.055),glass,false)
                    _box(self,Vector3(1.45,1.55,0.10),Vector3(wx,wy,cz+d/2+0.055),glass,false)
                for j in range(max(2,int(d/3.0))):
                    var wz = cz - d/2 + 1.7 + j*3.0
                    _box(self,Vector3(0.10,1.55,1.45),Vector3(cx-w/2-0.055,2.0+f*3.0,wz),glass,false)
                    _box(self,Vector3(0.10,1.55,1.45),Vector3(cx+w/2+0.055,2.0+f*3.0,wz),glass,false)
            _box(self,Vector3(w*0.45,0.8,d*0.45),Vector3(cx,h+0.4,cz),concrete,false)
    var water = _mat(Color(0.015,0.12,0.19),0.18,0.25)
    _box(self,Vector3(50,0.3,190),Vector3(115,-0.2,0),water,false)
    _box(self,Vector3(9,0.5,75),Vector3(87,0.0,-48),cream)
    for z in range(-82,-12,7):
        _box(self,Vector3(0.35,1.2,0.35),Vector3(82,0.5,z),concrete)
        _box(self,Vector3(0.35,1.2,0.35),Vector3(92,0.5,z),concrete)
    var lamp_mat = _mat(Color(0.12,0.14,0.16),0.4,0.7)
    var glow = _mat(Color(1.0,0.72,0.38),0.2,0.1)
    for x in [-54,-24,6,36,66]:
        for z in range(-80,81,30):
            _box(self,Vector3(0.18,6,0.18),Vector3(x,3,z),lamp_mat,false)
            _box(self,Vector3(1.0,0.16,0.35),Vector3(x+0.4,5.8,z),glow,false)

func _make_hud():
    hud = CanvasLayer.new()
    var script = load("res://scripts/hud.gd")
    hud.set_script(script)
    add_child(hud)
    hud.game = self
