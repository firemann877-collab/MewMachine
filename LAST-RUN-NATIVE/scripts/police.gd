extends CharacterBody3D
var target: Node3D
var speed := 10.0
var hit_points := 3
var attack_timer := 0.0

func _ready():
    var s=CapsuleShape3D.new(); s.radius=0.48; s.height=1.8
    var cs=CollisionShape3D.new(); cs.shape=s; cs.position.y=0.9; add_child(cs)
    var m=MeshInstance3D.new(); var mesh=CapsuleMesh.new(); mesh.radius=0.45; mesh.height=1.8; m.mesh=mesh
    var mat=StandardMaterial3D.new(); mat.albedo_color=Color(0.035,0.07,0.16); m.material_override=mat; m.position.y=0.9; add_child(m)
    var badge=MeshInstance3D.new(); var b=BoxMesh.new(); b.size=Vector3(0.28,0.18,0.05); badge.mesh=b
    var gold=StandardMaterial3D.new(); gold.albedo_color=Color(0.95,0.68,0.12); badge.material_override=gold; badge.position=Vector3(0,1.25,-0.43); add_child(badge)

func _physics_process(delta):
    if not is_instance_valid(target): return
    var diff=target.global_position-global_position; diff.y=0
    if diff.length()>2.2:
        velocity.x=diff.normalized().x*speed
        velocity.z=diff.normalized().z*speed
        look_at(global_position+diff,Vector3.UP)
    else:
        velocity.x=0; velocity.z=0
        attack_timer-=delta
        if attack_timer<=0:
            attack_timer=1.3
            if target.has_method("take_damage"): target.take_damage(8)
    velocity.y-=20*delta
    move_and_slide()

func take_hit():
    hit_points-=1
    if hit_points<=0: queue_free()
