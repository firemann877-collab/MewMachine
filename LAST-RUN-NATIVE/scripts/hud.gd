extends CanvasLayer
var game
var root: Control

func _ready():
    root=Control.new(); root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT); root.mouse_filter=Control.MOUSE_FILTER_IGNORE; add_child(root)
    root.draw.connect(_draw_hud)

func _draw_hud():
    if not is_instance_valid(game): return
    var size=root.size
    _panel(Rect2(28,26,370,104),Color(0.015,0.025,0.04,0.82))
    root.draw_string(ThemeDB.fallback_font,Vector2(48,55),"LAST RUN  /  SOUTH COAST",HORIZONTAL_ALIGNMENT_LEFT,-1,15,Color(0.38,0.76,1))
    var task="Steal the blue coupe" if game.mission_stage==0 and not game.car.driven else ("Reach the marina" if game.mission_stage==0 else ("Go downtown" if game.mission_stage==1 else "FREE ROAM"))
    root.draw_string(ThemeDB.fallback_font,Vector2(48,91),task,HORIZONTAL_ALIGNMENT_LEFT,-1,23,Color(0.96,0.97,1))
    root.draw_string(ThemeDB.fallback_font,Vector2(size.x-230,55),"WANTED",HORIZONTAL_ALIGNMENT_LEFT,-1,14,Color(0.8,0.83,0.9))
    var stars="★".repeat(game.wanted)+"☆".repeat(5-game.wanted)
    root.draw_string(ThemeDB.fallback_font,Vector2(size.x-230,88),stars,HORIZONTAL_ALIGNMENT_LEFT,-1,25,Color(1.0,0.72,0.22))
    var center=Vector2(size.x-112, size.y-115)
    root.draw_circle(center,82,Color(0.01,0.025,0.04,0.82))
    for i in range(-2,3):
        root.draw_line(center+Vector2(i*28,-72),center+Vector2(i*28,72),Color(0.32,0.39,0.46,0.7),2)
        root.draw_line(center+Vector2(-72,i*28),center+Vector2(72,i*28),Color(0.32,0.39,0.46,0.7),2)
    var actor=game.car if game.car.driven else game.player
    var dot=center+Vector2(actor.global_position.x,actor.global_position.z)*1.35
    root.draw_circle(dot,5,Color(0.2,0.85,1))
    if is_instance_valid(game.marker):
        var md=game.marker.global_position-actor.global_position
        root.draw_circle(center+Vector2(md.x,md.z)*1.35,4,Color(0.2,1,0.65))
    _panel(Rect2(28,size.y-74,460,46),Color(0.015,0.025,0.04,0.75))
    var hints="WASD / LEFT STICK  Move     E / A  Enter vehicle     RMB / RT  Fire"
    root.draw_string(ThemeDB.fallback_font,Vector2(44,size.y-45),hints,HORIZONTAL_ALIGNMENT_LEFT,-1,13,Color(0.82,0.86,0.92))
    if game.message_time>0:
        var w=minf(size.x-80,680)
        _panel(Rect2((size.x-w)/2,size.y*0.18,w,48),Color(0.015,0.025,0.04,0.88))
        root.draw_string(ThemeDB.fallback_font,Vector2((size.x-w)/2+18,size.y*0.18+31),game.message,HORIZONTAL_ALIGNMENT_LEFT,w-36,17,Color(0.92,0.96,1))

func _panel(rect: Rect2,color: Color):
    root.draw_rect(rect,color,true)
    root.draw_rect(rect,Color(0.23,0.39,0.52,0.7),false,1.0)
