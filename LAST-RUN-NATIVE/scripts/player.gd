extends CharacterBody3D
var game
var speed := 7.0
var gravity := 22.0
var yaw := 0.0
var pitch := -0.12
var camera: Camera3D
var body_mesh: MeshInstance3D
var cooldown := 0.0
var health := 100

func _ready():
    var capsule = CapsuleShape3D.new(); capsule.radius = 0.42; capsule.height = 1.8
    var cs = CollisionShape3D.new(); cs.shape = capsule; cs.position.y = 0.9; add_child(cs)
    body_mesh = MeshInstance3D.new()
    var bm = CapsuleMesh.new(); bm.radius = 0.4; bm.height = 1.7; body_mesh.mesh = bm
    var mat = StandardMaterial3D.new(); mat.albedo_color = Color(0.12,0.22,0.30); mat.roughness = 0.8
    body_mesh.material_override = mat; body_mesh.position.y = 0.9; add_child(body_mesh)
    var head = MeshInstance3D.new(); var hm = SphereMesh.new(); hm.radius=0.23; hm.height=0.46; head.mesh=hm
    var skin=StandardMaterial3D.new(); skin.albedo_color=Color(0.62,0.43,0.31); head.material_override=skin; head.position.y=1.88; add_child(head)
    camera = Camera3D.new(); camera.position = Vector3(0,2.8,6.2); camera.rotation.x = -0.28; camera.current = true; add_child(camera)

func _unhandled_input(event):
    if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
        yaw -= event.relative.x * 0.0025
        pitch = clampf(pitch - event.relative.y*0.002, -0.65, 0.35)
    if event is InputEventJoypadMotion:
        if event.axis == JOY_AXIS_RIGHT_X: yaw -= event.axis_value * 0.035
        if event.axis == JOY_AXIS_RIGHT_Y: pitch = clampf(pitch + event.axis_value*0.025,-0.65,0.35)

func _physics_process(delta):
    if game.car.driven:
        global_position = game.car.global_position
        visible = false
        return
    visible = true
    camera.current = true
    rotation.y = yaw
    var input_dir = Vector2(Input.get_action_strength("move_right")-Input.get_action_strength("move_left"),Input.get_action_strength("move_back")-Input.get_action_strength("move_forward"))
    var dir = (global_transform.basis * Vector3(input_dir.x,0,input_dir.y)).normalized()
    var top_speed = 11.0 if Input.is_action_pressed("sprint") else 7.0
    velocity.x = move_toward(velocity.x,dir.x*top_speed,28*delta)
    velocity.z = move_toward(velocity.z,dir.z*top_speed,28*delta)
    if not is_on_floor(): velocity.y -= gravity*delta
    else: velocity.y = -0.1
    move_and_slide()
    cooldown = maxf(0,cooldown-delta)
    if Input.is_action_just_pressed("interact") and global_position.distance_to(game.car.global_position)<4.0:
        game.car.driven = true
        game.car.global_position = global_position + Vector3(0,0.2,0)
        game.set_message("Vehicle acquired. Drive to the blue marker at the marina.",5)
    if Input.is_action_just_pressed("fire") and cooldown<=0:
        _shoot(); cooldown=0.35

func _shoot():
    var from = camera.global_position
    var to = from + -camera.global_transform.basis.z*90.0
    var query = PhysicsRayQueryParameters3D.create(from,to)
    query.exclude = [self]
    var hit = get_world_3d().direct_space_state.intersect_ray(query)
    if not hit.is_empty():
        var obj = hit.collider
        if obj.has_method("take_hit"): obj.take_hit()
    game.raise_wanted(1)

func take_damage(amount: int):
    health = maxi(0, health - amount)
    if health == 0:
        health = 100
        global_position = Vector3(3, 0.1, 9)
        game.car.driven = false
        game.car.speed = 0
        game.set_message("BUSTED — you made it back to the safehouse.", 5)
