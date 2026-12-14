extends CharacterBody3D
var game
var driven := false
var speed := 0.0
var steering := 0.0
var yaw := 0.0
var camera: Camera3D
var wheels: Array[MeshInstance3D] = []
var body_mat: StandardMaterial3D

func _ready():
    var shape=BoxShape3D.new(); shape.size=Vector3(2.0,0.85,4.2)
    var cs=CollisionShape3D.new(); cs.shape=shape; cs.position.y=0.75; add_child(cs)
    var body=MeshInstance3D.new(); var bm=BoxMesh.new(); bm.size=Vector3(2.0,0.72,4.2); body.mesh=bm
    body_mat=StandardMaterial3D.new(); body_mat.albedo_color=Color(0.025,0.28,0.58); body_mat.metallic=0.72; body_mat.roughness=0.24
    body.material_override=body_mat; body.position.y=0.8; add_child(body)
    var cabin=MeshInstance3D.new(); var cm=BoxMesh.new(); cm.size=Vector3(1.62,0.65,2.0); cabin.mesh=cm
    var glass=StandardMaterial3D.new(); glass.albedo_color=Color(0.025,0.075,0.11); glass.metallic=0.65; glass.roughness=0.12
    cabin.material_override=glass; cabin.position=Vector3(0,1.42,-0.15); add_child(cabin)
    for x in [-0.92,0.92]:
        for z in [-1.35,1.35]:
            var w=MeshInstance3D.new(); var wm=CylinderMesh.new(); wm.top_radius=0.38; wm.bottom_radius=0.38; wm.height=0.24; w.mesh=wm
            w.rotation.z=PI/2; w.position=Vector3(x,0.43,z)
            var rubber=StandardMaterial3D.new(); rubber.albedo_color=Color(0.025,0.03,0.035); w.material_override=rubber; add_child(w); wheels.append(w)
    var lightmat=StandardMaterial3D.new(); lightmat.albedo_color=Color(0.9,0.93,1); lightmat.emission_enabled=true; lightmat.emission=Color(0.8,0.85,1)
    for x in [-0.65,0.65]:
        var l=MeshInstance3D.new(); var lm=BoxMesh.new(); lm.size=Vector3(0.42,0.18,0.08); l.mesh=lm; l.material_override=lightmat; l.position=Vector3(x,0.82,-2.12); add_child(l)
    camera=Camera3D.new(); camera.position=Vector3(0,4.2,8.5); camera.rotation.x=-0.32; camera.current=false; add_child(camera)

func _physics_process(delta):
    if not driven: return
    camera.current=true
    var throttle=Input.get_action_strength("move_forward")-Input.get_action_strength("move_back")
    var turn=Input.get_action_strength("move_right")-Input.get_action_strength("move_left")
    var max_speed=34.0
    speed=move_toward(speed,throttle*max_speed, (25.0 if throttle!=0 else 13.0)*delta)
    if Input.is_action_pressed("handbrake"): speed=move_toward(speed,0,35*delta)
    steering=move_toward(steering,turn,3.5*delta)
    yaw += -steering*clampf(absf(speed)/max_speed,0.15,1.0)*1.45*delta*signf(speed)
    rotation.y=yaw
    velocity= -global_transform.basis.z*speed
    velocity.y -= 20*delta
    move_and_slide()
    for w in wheels: w.rotate_x(-speed*delta/0.38)
    if Input.is_action_just_pressed("interact") and absf(speed)<1.5:
        driven=false; camera.current=false; speed=0
        game.player.global_position=global_position+global_transform.basis.x*2.3
        game.player.yaw=yaw
        game.set_message("Back on foot.",2)
