import unreal
import build_water_system as ws

BP_PATH = ws.BP_PATH
MAT_PATH = ws.MAT_PATH
bpt = unreal.BlueprintToolset
bel = unreal.BlueprintEditorLibrary
pin_lib = unreal.BlueprintGraphPinLibrary
editor_lib = unreal.EditorAssetLibrary
asset_tools = unreal.AssetToolsHelpers.get_asset_tools()

GraphBuilder = ws.GraphBuilder
add_var = ws.add_var
compile_and_save_bp = ws.compile_and_save_bp
ensure_dir = ws.ensure_dir
delete_if_exists = ws.delete_if_exists

ENV_RECT_LIGHT_COUNT = 18


def log(msg):
    unreal.log(f"[PoolCore:Env] {msg}")


def create_env_mpc():
    ensure_dir(MAT_PATH)
    full_path = f"{MAT_PATH}/MPC_PoolCoreEnv"
    if editor_lib.does_asset_exist(full_path):
        mpc = editor_lib.load_asset(full_path)
    else:
        factory = unreal.MaterialParameterCollectionFactoryNew()
        mpc = asset_tools.create_asset("MPC_PoolCoreEnv", MAT_PATH, unreal.MaterialParameterCollection, factory)
    if mpc is None:
        raise RuntimeError(f"Failed to create MPC: {full_path}")

    scalars = []
    for name, val in [
        ("RainIntensity", 0.0),
        ("CloudCoverage", 0.0),
        ("CloudDensityScale", 1.0),
        ("OceanEmissiveScale", 1.0),
        ("LightningFlash", 0.0),
    ]:
        p = unreal.CollectionScalarParameter()
        p.set_editor_property("parameter_name", unreal.Name(name))
        p.set_editor_property("default_value", float(val))
        scalars.append(p)
    mpc.set_editor_property("scalar_parameters", scalars)

    vectors = []
    for name, rgba in [
        ("CloudTint", (1.0, 1.0, 1.0, 1.0)),
        ("OceanTint", (1.0, 1.0, 1.0, 1.0)),
    ]:
        p = unreal.CollectionVectorParameter()
        p.set_editor_property("parameter_name", unreal.Name(name))
        p.set_editor_property("default_value", unreal.LinearColor(*rgba))
        vectors.append(p)
    mpc.set_editor_property("vector_parameters", vectors)

    editor_lib.save_loaded_asset(mpc)
    log(f"MPC ready: {full_path} ({len(scalars)} scalars, {len(vectors)} vectors)")
    return mpc


def _sel4_float(gb, idx_src, v0, v1, v2, v3, x, y):
    eq1 = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, 1, x, y + 60)
    eq2 = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, 2, x, y + 120)
    eq3 = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, 3, x, y + 180)
    s1 = gb.node("KismetMathLibrary.SelectFloat", x + 160, y)
    gb.set_val(s1, "A", str(v1))
    gb.set_val(s1, "B", str(v0))
    gb.link(eq1, None, s1, "bPickA")
    s2 = gb.node("KismetMathLibrary.SelectFloat", x + 310, y + 60)
    gb.set_val(s2, "A", str(v2))
    gb.link(s1, None, s2, "B")
    gb.link(eq2, None, s2, "bPickA")
    s3 = gb.node("KismetMathLibrary.SelectFloat", x + 460, y + 120)
    gb.set_val(s3, "A", str(v3))
    gb.link(s2, None, s3, "B")
    gb.link(eq3, None, s3, "bPickA")
    return s3


def _sel4_str(gb, idx_src, s0, s1, s2, s3, x, y):
    eq1 = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, 1, x, y + 60)
    eq2 = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, 2, x, y + 120)
    eq3 = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, 3, x, y + 180)
    n1 = gb.node("KismetMathLibrary.SelectString", x + 160, y)
    gb.set_val(n1, "A", s1)
    gb.set_val(n1, "B", s0)
    gb.link(eq1, None, n1, "bPickA")
    n2 = gb.node("KismetMathLibrary.SelectString", x + 310, y + 60)
    gb.set_val(n2, "A", s2)
    gb.link(n1, None, n2, "B")
    gb.link(eq2, None, n2, "bPickA")
    n3 = gb.node("KismetMathLibrary.SelectString", x + 460, y + 120)
    gb.set_val(n3, "A", s3)
    gb.link(n2, None, n3, "B")
    gb.link(eq3, None, n3, "bPickA")
    return n3


def _lerp_color(gb, r0, g0, b0, r1, g1, b1, alpha, x, y):
    lr = gb.node("KismetMathLibrary.Lerp", x, y)
    gb.set_val(lr, "A", str(r0))
    gb.set_val(lr, "B", str(r1))
    gb.link(alpha[0], alpha[1], lr, "Alpha")
    lg = gb.node("KismetMathLibrary.Lerp", x, y + 80)
    gb.set_val(lg, "A", str(g0))
    gb.set_val(lg, "B", str(g1))
    gb.link(alpha[0], alpha[1], lg, "Alpha")
    lb = gb.node("KismetMathLibrary.Lerp", x, y + 160)
    gb.set_val(lb, "A", str(b0))
    gb.set_val(lb, "B", str(b1))
    gb.link(alpha[0], alpha[1], lb, "Alpha")
    return lr, lg, lb


def _lerp_chan(gb, a_src, b_val, alpha, x, y):
    n = gb.node("KismetMathLibrary.Lerp", x, y)
    gb.link(a_src[0], a_src[1], n, "A")
    gb.set_val(n, "B", str(b_val))
    gb.link(alpha[0], alpha[1], n, "Alpha")
    return n


def create_bp_env_controller(audio_map, mpc):
    ensure_dir(BP_PATH)
    full_path = f"{BP_PATH}/BP_EnvironmentController"
    delete_if_exists(full_path)

    bp = bpt.create(BP_PATH, "BP_EnvironmentController", unreal.Actor)
    if bp is None:
        raise RuntimeError("Failed to create BP_EnvironmentController")

    # Public / HUD-readable state
    add_var(bp, "TimeOfDay", "Float", "13.5", "Environment", editable=True)
    add_var(bp, "WeatherIndex", "Integer", "0", "Environment", editable=True)
    add_var(bp, "bAutoCycleTime", "Boolean", "false", "Environment", editable=True)
    add_var(bp, "ShowHUD", "Boolean", "true", "Environment", editable=True)
    add_var(bp, "bMenuOpen", "Boolean", "false", "Environment", editable=True)

    # Editable scene & asset references
    add_var(bp, "SunLight", "DirectionalLight Object Reference", None, "EnvRefs", editable=True)
    add_var(bp, "SkyLightActor", "SkyLight Object Reference", None, "EnvRefs", editable=True)
    add_var(bp, "SkyAtmosActor", "SkyAtmosphere Object Reference", None, "EnvRefs", editable=True)
    add_var(bp, "HeightFogActor", "ExponentialHeightFog Object Reference", None, "EnvRefs", editable=True)
    add_var(bp, "EnvMPC", "MaterialParameterCollection Object Reference", None, "EnvRefs", editable=True)
    add_var(bp, "SoundRainOutdoor", "SoundBase Object Reference", None, "EnvAudio", editable=True)
    add_var(bp, "SoundRainIndoor", "SoundBase Object Reference", None, "EnvAudio", editable=True)
    add_var(bp, "SoundThunder", "SoundBase Object Reference", None, "EnvAudio", editable=True)
    for i in range(ENV_RECT_LIGHT_COUNT):
        add_var(bp, f"RectLight_{i:02d}", "RectLight Object Reference", None, "EnvLights", editable=True)
        add_var(bp, f"BaseInt_{i:02d}", "Float", "0.0", "EnvLights", editable=True)

    # Internal state
    add_var(bp, "PlayerCtrl", "PlayerController Object Reference", None, "EnvState")
    add_var(bp, "RainOutComp", "AudioComponent Object Reference", None, "EnvState")
    add_var(bp, "RainInComp", "AudioComponent Object Reference", None, "EnvState")
    add_var(bp, "TimePresetIndex", "Integer", "1", "EnvState")
    add_var(bp, "TargetTimeOfDay", "Float", "13.5", "EnvState")
    add_var(bp, "bUsingTimePresetLerp", "Boolean", "false", "EnvState")
    add_var(bp, "CurCloudCov", "Float", "0.0", "EnvState")
    add_var(bp, "CurCloudDens", "Float", "1.0", "EnvState")
    add_var(bp, "CurFogDens", "Float", "0.0004", "EnvState")
    add_var(bp, "CurFogExt", "Float", "0.35", "EnvState")
    add_var(bp, "CurRain", "Float", "0.0", "EnvState")
    add_var(bp, "CurWeatherDim", "Float", "1.0", "EnvState")
    add_var(bp, "LightningFlash", "Float", "0.0", "EnvState")
    add_var(bp, "LightningTimer", "Float", "1.8", "EnvState")
    add_var(bp, "PendingThunderDelay", "Float", "-1.0", "EnvState")

    bpt.compile_blueprint(bp, False)
    cdo = unreal.get_default_object(bp.generated_class())
    cdo.set_editor_property("EnvMPC", mpc)
    if audio_map.get("rain_outdoor"):
        cdo.set_editor_property("SoundRainOutdoor", audio_map["rain_outdoor"])
    if audio_map.get("rain_indoor"):
        cdo.set_editor_property("SoundRainIndoor", audio_map["rain_indoor"])
    if audio_map.get("thunder"):
        cdo.set_editor_property("SoundThunder", audio_map["thunder"])

    ev_graph = bel.find_event_graph(bp)
    gb = GraphBuilder(bp, ev_graph)
    bge = unreal.BlueprintGraphEditor.get_graph_editor(ev_graph)

    # ---------------- BEGIN PLAY: Cache PlayerController & Spawn Rain Audio Loops ----------------
    ev_bp = gb.event("ReceiveBeginPlay", 0, -400)
    get_pc = gb.node("GameplayStatics.GetPlayerController", 220, -240)
    gb.set_val(get_pc, "PlayerIndex", "0")
    s_pc = gb.set_var("PlayerCtrl", 280, -400)
    gb.link(get_pc, "ReturnValue", s_pc, "PlayerCtrl")

    g_sro = gb.get_var("SoundRainOutdoor", 540, -240)
    sp_ro = gb.node("GameplayStatics.SpawnSound2D", 580, -400)
    gb.link(g_sro, "SoundRainOutdoor", sp_ro, "Sound")
    gb.set_val(sp_ro, "VolumeMultiplier", "0.0001")
    gb.set_val(sp_ro, "PitchMultiplier", "1.0")
    gb.set_val(sp_ro, "bAutoDestroy", "false")
    s_ro = gb.set_var("RainOutComp", 880, -400)
    gb.link(sp_ro, "ReturnValue", s_ro, "RainOutComp")

    g_sri = gb.get_var("SoundRainIndoor", 1120, -240)
    sp_ri = gb.node("GameplayStatics.SpawnSound2D", 1160, -400)
    gb.link(g_sri, "SoundRainIndoor", sp_ri, "Sound")
    gb.set_val(sp_ri, "VolumeMultiplier", "0.0001")
    gb.set_val(sp_ri, "PitchMultiplier", "1.0")
    gb.set_val(sp_ri, "bAutoDestroy", "false")
    s_ri = gb.set_var("RainInComp", 1460, -400)
    gb.link(sp_ri, "ReturnValue", s_ri, "RainInComp")
    gb.flow(ev_bp, s_pc, sp_ro, s_ro, sp_ri, s_ri)

    # ---------------- TICK ----------------
    ev_tk = gb.event("ReceiveTick", 0, 0)
    dt = (ev_tk, "DeltaSeconds")

    seq = gb.node("|ExecutionSequence", 260, 0)
    bge.add_node_pin(seq)  # then_2
    bge.add_node_pin(seq)  # then_3
    bge.add_node_pin(seq)  # then_4
    gb.flow(ev_tk, seq)

    # ---- SEQ 0: Input Polling (T, Y, P, H, [, ]) gated by NOT bMenuOpen ----
    g_pc_v = gb.get_var("PlayerCtrl", 260, 260)
    iv_pc = gb.node("KismetSystemLibrary.IsValid", 460, 260)
    gb.link(g_pc_v, "PlayerCtrl", iv_pc, "Object")
    g_mopen = gb.get_var("bMenuOpen", 260, 340)
    not_mopen = gb.node("KismetMathLibrary.Not_PreBool", 460, 340)
    gb.link(g_mopen, "bMenuOpen", not_mopen, "A")
    can_poll = gb.math_op("KismetMathLibrary.BooleanAND", (iv_pc, None), (not_mopen, None), 580, 280)
    br_pc = gb.node("|IfThenElse", 480, 100)
    gb.link(seq, "then_0", br_pc, None)
    gb.link(can_poll, None, br_pc, "Condition")

    # Ensure PC fallback if BeginPlay happened before PC spawned
    iv_pc_fb = gb.node("KismetSystemLibrary.IsValid", 640, 260)
    gb.link(g_pc_v, "PlayerCtrl", iv_pc_fb, "Object")
    not_pc_fb = gb.node("KismetMathLibrary.Not_PreBool", 780, 260)
    gb.link(iv_pc_fb, None, not_pc_fb, "A")
    br_pc_fb = gb.node("|IfThenElse", 700, 180)
    gb.link(br_pc, "else", br_pc_fb, None)
    gb.link(not_pc_fb, None, br_pc_fb, "Condition")
    s_pc_fb = gb.set_var("PlayerCtrl", 920, 180)
    gb.link(get_pc, "ReturnValue", s_pc_fb, "PlayerCtrl")
    gb.link(br_pc_fb, "then", s_pc_fb, None)

    def key_just(key_name, x, y):
        n = gb.node("PlayerController.WasInputKeyJustPressed", x, y)
        gb.link(g_pc_v, "PlayerCtrl", n, "self")
        gb.set_val(n, "Key", key_name)
        return n

    def key_down(key_name, x, y):
        n = gb.node("PlayerController.IsInputKeyDown", x, y)
        gb.link(g_pc_v, "PlayerCtrl", n, "self")
        gb.set_val(n, "Key", key_name)
        return n

    # T: Cycle Time Presets (0: 06:00 Dawn, 1: 13:30 Noon, 2: 18:00 Sunset, 3: 23:30 Night)
    k_t = key_just("T", 700, -40)
    br_t = gb.node("|IfThenElse", 920, -40)
    gb.link(br_pc, "then", br_t, None)
    gb.link(k_t, "ReturnValue", br_t, "Condition")

    g_tp = gb.get_var("TimePresetIndex", 920, 120)
    tp_add = gb.math_op("KismetMathLibrary.Add_IntInt", (g_tp, "TimePresetIndex"), 1, 1100, 120)
    tp_mod = gb.math_op("KismetMathLibrary.Percent_IntInt", (tp_add, None), 4, 1260, 120)
    s_tp = gb.set_var("TimePresetIndex", 1160, -80)
    gb.link(tp_mod, None, s_tp, "TimePresetIndex")
    t_preset_hr = _sel4_float(gb, (s_tp, "Output_Get"), 6.0, 13.5, 18.0, 23.5, 1380, -240)
    s_ttgt = gb.set_var("TargetTimeOfDay", 1420, -80)
    gb.link(t_preset_hr, None, s_ttgt, "TargetTimeOfDay")
    s_ulerp_t = gb.set_var("bUsingTimePresetLerp", 1680, -80)
    gb.set_val(s_ulerp_t, "bUsingTimePresetLerp", "true")
    s_auto_f = gb.set_var("bAutoCycleTime", 1960, -80)
    gb.set_val(s_auto_f, "bAutoCycleTime", "false")
    gb.link(br_t, "then", s_tp, None)
    gb.flow(s_tp, s_ttgt, s_ulerp_t, s_auto_f)

    # Y: Cycle Weather (0: Clear, 1: Overcast, 2: Rain, 3: Storm)
    k_y = key_just("Y", 2000, 140)
    br_y = gb.node("|IfThenElse", 2240, 0)
    gb.link(br_t, "else", br_y, None)
    gb.link(s_auto_f, None, br_y, None)
    gb.link(k_y, "ReturnValue", br_y, "Condition")

    g_wi = gb.get_var("WeatherIndex", 2240, 160)
    wi_add = gb.math_op("KismetMathLibrary.Add_IntInt", (g_wi, "WeatherIndex"), 1, 2420, 160)
    wi_mod = gb.math_op("KismetMathLibrary.Percent_IntInt", (wi_add, None), 4, 2580, 160)
    s_wi = gb.set_var("WeatherIndex", 2520, -40)
    gb.link(wi_mod, None, s_wi, "WeatherIndex")
    gb.link(br_y, "then", s_wi, None)

    # P: Toggle Auto Day-Night Cycle
    k_p = key_just("P", 2640, 140)
    br_p = gb.node("|IfThenElse", 2860, 0)
    gb.link(br_y, "else", br_p, None)
    gb.link(s_wi, None, br_p, None)
    gb.link(k_p, "ReturnValue", br_p, "Condition")

    g_auto = gb.get_var("bAutoCycleTime", 2860, 160)
    not_auto = gb.node("KismetMathLibrary.Not_PreBool", 3040, 160)
    gb.link(g_auto, "bAutoCycleTime", not_auto, "A")
    s_auto = gb.set_var("bAutoCycleTime", 3120, -40)
    gb.link(not_auto, None, s_auto, "bAutoCycleTime")
    s_ulerp_p = gb.set_var("bUsingTimePresetLerp", 3380, -40)
    gb.set_val(s_ulerp_p, "bUsingTimePresetLerp", "false")
    gb.link(br_p, "then", s_auto, None)
    gb.flow(s_auto, s_ulerp_p)

    # H: Toggle HUD
    k_h = key_just("H", 3460, 140)
    br_h = gb.node("|IfThenElse", 3680, 0)
    gb.link(br_p, "else", br_h, None)
    gb.link(s_ulerp_p, None, br_h, None)
    gb.link(k_h, "ReturnValue", br_h, "Condition")

    g_hud = gb.get_var("ShowHUD", 3680, 160)
    not_hud = gb.node("KismetMathLibrary.Not_PreBool", 3860, 160)
    gb.link(g_hud, "ShowHUD", not_hud, "A")
    s_hud = gb.set_var("ShowHUD", 3940, -40)
    gb.link(not_hud, None, s_hud, "ShowHUD")
    gb.link(br_h, "then", s_hud, None)

    # [ / ] : Hold to scrub 24h time backward / forward (4.0 hr/sec)
    k_lb = key_down("LeftBracket", 4000, 180)
    k_rb = key_down("RightBracket", 4000, 280)
    scrub_l = gb.node("KismetMathLibrary.SelectFloat", 4220, 180)
    gb.set_val(scrub_l, "A", "-4.0")
    gb.set_val(scrub_l, "B", "0.0")
    gb.link(k_lb, "ReturnValue", scrub_l, "bPickA")
    scrub_r = gb.node("KismetMathLibrary.SelectFloat", 4220, 280)
    gb.set_val(scrub_r, "A", "4.0")
    gb.set_val(scrub_r, "B", "0.0")
    gb.link(k_rb, "ReturnValue", scrub_r, "bPickA")
    scrub_rate = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (scrub_l, None), (scrub_r, None), 4400, 230)
    scrub_active = gb.math_op("KismetMathLibrary.BooleanOR", (k_lb, "ReturnValue"), (k_rb, "ReturnValue"), 4400, 320)

    br_scr = gb.node("|IfThenElse", 4420, 0)
    gb.link(br_h, "else", br_scr, None)
    gb.link(s_hud, None, br_scr, None)
    gb.link(scrub_active, None, br_scr, "Condition")

    g_tod = gb.get_var("TimeOfDay", 4420, 420)
    scr_dt = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (scrub_rate, None), dt, 4600, 230)
    scr_raw = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_tod, "TimeOfDay"), (scr_dt, None), 4780, 230)
    scr_lt0 = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (scr_raw, None), 0.0, 4780, 320)
    scr_p24 = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (scr_raw, None), 24.0, 4940, 320)
    scr_w1 = gb.node("KismetMathLibrary.SelectFloat", 5100, 240)
    gb.link(scr_p24, None, scr_w1, "A")
    gb.link(scr_raw, None, scr_w1, "B")
    gb.link(scr_lt0, None, scr_w1, "bPickA")
    scr_ge24 = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (scr_w1, None), 24.0, 5100, 340)
    scr_m24 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (scr_w1, None), 24.0, 5260, 340)
    scr_w2 = gb.node("KismetMathLibrary.SelectFloat", 5420, 260)
    gb.link(scr_m24, None, scr_w2, "A")
    gb.link(scr_w1, None, scr_w2, "B")
    gb.link(scr_ge24, None, scr_w2, "bPickA")
    s_tod_scr = gb.set_var("TimeOfDay", 4720, -40)
    gb.link(scr_w2, None, s_tod_scr, "TimeOfDay")
    s_ul_scr = gb.set_var("bUsingTimePresetLerp", 4980, -40)
    gb.set_val(s_ul_scr, "bUsingTimePresetLerp", "false")
    gb.link(br_scr, "then", s_tod_scr, None)
    gb.flow(s_tod_scr, s_ul_scr)

    # ---- SEQ 1: Time Progression (Auto Cycle / Preset Circular Lerp) & Weather Interpolation ----
    g_auto2 = gb.get_var("bAutoCycleTime", 480, 740)
    br_auto = gb.node("|IfThenElse", 680, 620)
    gb.link(seq, "then_1", br_auto, None)
    gb.link(g_auto2, "bAutoCycleTime", br_auto, "Condition")

    auto_inc = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", dt, 0.12, 680, 840)
    auto_raw = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_tod, "TimeOfDay"), (auto_inc, None), 860, 840)
    auto_ge24 = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (auto_raw, None), 24.0, 860, 920)
    auto_m24 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (auto_raw, None), 24.0, 1020, 920)
    auto_w = gb.node("KismetMathLibrary.SelectFloat", 1180, 840)
    gb.link(auto_m24, None, auto_w, "A")
    gb.link(auto_raw, None, auto_w, "B")
    gb.link(auto_ge24, None, auto_w, "bPickA")
    s_tod_auto = gb.set_var("TimeOfDay", 960, 620)
    gb.link(auto_w, None, s_tod_auto, "TimeOfDay")
    gb.link(br_auto, "then", s_tod_auto, None)

    g_ul2 = gb.get_var("bUsingTimePresetLerp", 960, 740)
    br_ul = gb.node("|IfThenElse", 1220, 620)
    gb.link(br_auto, "else", br_ul, None)
    gb.link(g_ul2, "bUsingTimePresetLerp", br_ul, "Condition")

    g_ttgt2 = gb.get_var("TargetTimeOfDay", 1220, 1020)
    cd_0 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_ttgt2, "TargetTimeOfDay"), (g_tod, "TimeOfDay"), 1400, 1020)
    cd_gt12 = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (cd_0, None), 12.0, 1400, 1100)
    cd_m24 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (cd_0, None), 24.0, 1560, 1100)
    cd_1 = gb.node("KismetMathLibrary.SelectFloat", 1720, 1020)
    gb.link(cd_m24, None, cd_1, "A")
    gb.link(cd_0, None, cd_1, "B")
    gb.link(cd_gt12, None, cd_1, "bPickA")
    cd_lt12 = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (cd_1, None), -12.0, 1720, 1120)
    cd_p24 = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (cd_1, None), 24.0, 1880, 1120)
    cd_fin = gb.node("KismetMathLibrary.SelectFloat", 2040, 1040)
    gb.link(cd_p24, None, cd_fin, "A")
    gb.link(cd_1, None, cd_fin, "B")
    gb.link(cd_lt12, None, cd_fin, "bPickA")

    max_step = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", dt, 6.0, 2040, 1160)
    neg_step = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (max_step, None), -1.0, 2200, 1160)
    cl_step = gb.node("KismetMathLibrary.FClamp", 2240, 1040)
    gb.link(cd_fin, None, cl_step, "Value")
    gb.link(neg_step, None, cl_step, "Min")
    gb.link(max_step, None, cl_step, "Max")
    lrp_raw = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (g_tod, "TimeOfDay"), (cl_step, None), 2420, 1040)
    lrp_lt0 = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (lrp_raw, None), 0.0, 2420, 1140)
    lrp_p24 = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (lrp_raw, None), 24.0, 2580, 1140)
    lrp_w1 = gb.node("KismetMathLibrary.SelectFloat", 2740, 1040)
    gb.link(lrp_p24, None, lrp_w1, "A")
    gb.link(lrp_raw, None, lrp_w1, "B")
    gb.link(lrp_lt0, None, lrp_w1, "bPickA")
    lrp_ge24 = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (lrp_w1, None), 24.0, 2740, 1140)
    lrp_m24 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (lrp_w1, None), 24.0, 2900, 1140)
    lrp_w2 = gb.node("KismetMathLibrary.SelectFloat", 3060, 1040)
    gb.link(lrp_m24, None, lrp_w2, "A")
    gb.link(lrp_w1, None, lrp_w2, "B")
    gb.link(lrp_ge24, None, lrp_w2, "bPickA")

    s_tod_lrp = gb.set_var("TimeOfDay", 1500, 620)
    gb.link(lrp_w2, None, s_tod_lrp, "TimeOfDay")
    abs_d = gb.node("KismetMathLibrary.Abs", 2240, 920)
    gb.link(cd_fin, None, abs_d, "A")
    done_ul = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (abs_d, None), 0.02, 2400, 920)
    br_ul_done = gb.node("|IfThenElse", 1780, 620)
    gb.link(done_ul, None, br_ul_done, "Condition")
    s_ul_done = gb.set_var("bUsingTimePresetLerp", 2040, 580)
    gb.set_val(s_ul_done, "bUsingTimePresetLerp", "false")
    s_tod_snap = gb.set_var("TimeOfDay", 2300, 580)
    gb.link(g_ttgt2, "TargetTimeOfDay", s_tod_snap, "TimeOfDay")
    gb.link(br_ul, "then", s_tod_lrp, None)
    gb.flow(s_tod_lrp, br_ul_done)
    gb.link(br_ul_done, "then", s_ul_done, None)
    gb.flow(s_ul_done, s_tod_snap)

    # Smooth weather targets (0=Clear, 1=Overcast, 2=Rain, 3=Storm)
    g_wi2 = gb.get_var("WeatherIndex", 480, 1460)
    tgt_ccov = _sel4_float(gb, (g_wi2, "WeatherIndex"), 0.0, 0.24, 0.36, 0.46, 680, 1340)
    tgt_cdens = _sel4_float(gb, (g_wi2, "WeatherIndex"), 1.0, 1.45, 1.85, 2.35, 680, 1580)
    tgt_fdens = _sel4_float(gb, (g_wi2, "WeatherIndex"), 0.0004, 0.0028, 0.0042, 0.0062, 680, 1820)
    tgt_fext = _sel4_float(gb, (g_wi2, "WeatherIndex"), 0.35, 0.85, 1.15, 1.45, 680, 2060)
    tgt_rain = _sel4_float(gb, (g_wi2, "WeatherIndex"), 0.0, 0.0, 0.62, 1.0, 680, 2300)
    tgt_wdim = _sel4_float(gb, (g_wi2, "WeatherIndex"), 1.0, 0.38, 0.24, 0.16, 680, 2540)

    def interp_var(vname, tgt_node, spd, x_exec, y_math):
        gv = gb.get_var(vname, x_exec, y_math)
        fi = gb.node("KismetMathLibrary.FInterpTo", x_exec + 160, y_math)
        gb.link(gv, vname, fi, "Current")
        gb.link(tgt_node, None, fi, "Target")
        gb.link(dt[0], dt[1], fi, "DeltaTime")
        gb.set_val(fi, "InterpSpeed", str(spd))
        sv = gb.set_var(vname, x_exec, 1280)
        gb.link(fi, None, sv, vname)
        return sv

    sv_cc = interp_var("CurCloudCov", tgt_ccov, 1.25, 2580, 1460)
    sv_cd = interp_var("CurCloudDens", tgt_cdens, 1.25, 2860, 1600)
    sv_fd = interp_var("CurFogDens", tgt_fdens, 1.25, 3140, 1740)
    sv_fe = interp_var("CurFogExt", tgt_fext, 1.25, 3420, 1880)
    sv_rn = interp_var("CurRain", tgt_rain, 1.25, 3700, 2020)
    sv_wd = interp_var("CurWeatherDim", tgt_wdim, 1.25, 3980, 2160)

    gb.link(s_tod_auto, None, sv_cc, None)
    gb.link(br_ul, "else", sv_cc, None)
    gb.link(br_ul_done, "else", sv_cc, None)
    gb.link(s_tod_snap, None, sv_cc, None)
    gb.flow(sv_cc, sv_cd, sv_fd, sv_fe, sv_rn, sv_wd)

    # ---- SEQ 2: Storm Lightning Flash & Delayed Distant Thunder ----
    g_lf = gb.get_var("LightningFlash", 480, 2940)
    fi_lf = gb.node("KismetMathLibrary.FInterpTo", 680, 2940)
    gb.link(g_lf, "LightningFlash", fi_lf, "Current")
    gb.set_val(fi_lf, "Target", "0.0")
    gb.link(dt[0], dt[1], fi_lf, "DeltaTime")
    gb.set_val(fi_lf, "InterpSpeed", "6.5")
    s_lf_dec = gb.set_var("LightningFlash", 680, 2800)
    gb.link(fi_lf, None, s_lf_dec, "LightningFlash")
    gb.link(seq, "then_2", s_lf_dec, None)

    is_storm = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", (g_wi2, "WeatherIndex"), 3, 940, 2940)
    br_storm = gb.node("|IfThenElse", 980, 2800)
    gb.link(s_lf_dec, None, br_storm, None)
    gb.link(is_storm, None, br_storm, "Condition")

    g_lt = gb.get_var("LightningTimer", 1180, 2940)
    lt_sub = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_lt, "LightningTimer"), dt, 1360, 2940)
    s_lt_dec = gb.set_var("LightningTimer", 1240, 2760)
    gb.link(lt_sub, None, s_lt_dec, "LightningTimer")
    lt_hit = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (s_lt_dec, "Output_Get"), 0.0, 1520, 2940)
    br_lf = gb.node("|IfThenElse", 1520, 2760)
    gb.link(br_storm, "then", s_lt_dec, None)
    gb.flow(s_lt_dec, br_lf)
    gb.link(lt_hit, None, br_lf, "Condition")

    s_lf_one = gb.set_var("LightningFlash", 1780, 2700)
    gb.set_val(s_lf_one, "LightningFlash", "1.0")
    r_th_del = gb.node("KismetMathLibrary.RandomFloatInRange", 1780, 2860)
    gb.set_val(r_th_del, "Min", "0.45")
    gb.set_val(r_th_del, "Max", "1.40")
    s_th_del = gb.set_var("PendingThunderDelay", 2040, 2700)
    gb.link(r_th_del, None, s_th_del, "PendingThunderDelay")
    r_lt_nxt = gb.node("KismetMathLibrary.RandomFloatInRange", 2040, 2860)
    gb.set_val(r_lt_nxt, "Min", "5.5")
    gb.set_val(r_lt_nxt, "Max", "12.5")
    s_lt_nxt = gb.set_var("LightningTimer", 2300, 2700)
    gb.link(r_lt_nxt, None, s_lt_nxt, "LightningTimer")
    gb.link(br_lf, "then", s_lf_one, None)
    gb.flow(s_lf_one, s_th_del, s_lt_nxt)

    # Clear flash if not in Storm
    s_lf_zero = gb.set_var("LightningFlash", 1240, 2980)
    gb.set_val(s_lf_zero, "LightningFlash", "0.0")
    gb.link(br_storm, "else", s_lf_zero, None)

    # Pending thunder countdown & PlaySound2D
    g_ptd = gb.get_var("PendingThunderDelay", 2480, 2980)
    ptd_act = gb.math_op("KismetMathLibrary.Greater_DoubleDouble", (g_ptd, "PendingThunderDelay"), 0.0, 2660, 2980)
    br_ptd = gb.node("|IfThenElse", 2680, 2800)
    gb.link(s_lt_nxt, None, br_ptd, None)
    gb.link(br_lf, "else", br_ptd, None)
    gb.link(s_lf_zero, None, br_ptd, None)
    gb.link(ptd_act, None, br_ptd, "Condition")

    ptd_sub = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_ptd, "PendingThunderDelay"), dt, 2900, 2980)
    s_ptd_dec = gb.set_var("PendingThunderDelay", 2940, 2800)
    gb.link(ptd_sub, None, s_ptd_dec, "PendingThunderDelay")
    ptd_fire = gb.math_op("KismetMathLibrary.Less_DoubleDouble", (s_ptd_dec, "Output_Get"), 0.001, 3160, 2980)
    br_th = gb.node("|IfThenElse", 3220, 2800)
    gb.link(br_ptd, "then", s_ptd_dec, None)
    gb.flow(s_ptd_dec, br_th)
    gb.link(ptd_fire, None, br_th, "Condition")

    s_ptd_off = gb.set_var("PendingThunderDelay", 3480, 2800)
    gb.set_val(s_ptd_off, "PendingThunderDelay", "-1.0")
    g_sth = gb.get_var("SoundThunder", 3480, 2980)
    r_thv = gb.node("KismetMathLibrary.RandomFloatInRange", 3480, 3060)
    gb.set_val(r_thv, "Min", "1.25")
    gb.set_val(r_thv, "Max", "1.65")
    ps_th = gb.node("GameplayStatics.PlaySound2D", 3760, 2800)
    gb.link(g_sth, "SoundThunder", ps_th, "Sound")
    gb.link(r_thv, None, ps_th, "VolumeMultiplier")
    gb.set_val(ps_th, "PitchMultiplier", "1.0")
    gb.link(br_th, "then", s_ptd_off, None)
    gb.flow(s_ptd_off, ps_th)

    # ---- SEQ 3: Apply Physical Sun/Moon, SkyAtmosphere, SkyLight, Fog, 16 RectLights, MPC_PoolCoreEnv ----
    g_tod_a = gb.get_var("TimeOfDay", 260, 3400)
    h_sub = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_tod_a, "TimeOfDay"), 6.0, 440, 3400)
    h_rad = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (h_sub, None), 0.26179939, 620, 3400)
    sin_el = gb.node("KismetMathLibrary.Sin", 800, 3400)
    gb.link(h_rad, None, sin_el, "A")

    # day_f: smooth dusk/dawn blend (-0.15..0.28 -> 0..1)
    day_f = gb.node("KismetMathLibrary.MapRangeClamped", 960, 3400)
    gb.link(sin_el, None, day_f, "Value")
    gb.set_val(day_f, "InRangeA", "-0.15")
    gb.set_val(day_f, "InRangeB", "0.28")
    gb.set_val(day_f, "OutRangeA", "0.0")
    gb.set_val(day_f, "OutRangeB", "1.0")

    # golden_f: warm sunrise/sunset band around sin_el=0.12
    g_diff = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (sin_el, None), 0.12, 960, 3540)
    g_abs = gb.node("KismetMathLibrary.Abs", 1140, 3540)
    gb.link(g_diff, None, g_abs, "A")
    g_div = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (g_abs, None), 0.26, 1300, 3540)
    g_inv = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", 1.0, (g_div, None), 1460, 3540)
    golden_f = gb.node("KismetMathLibrary.FClamp", 1620, 3540)
    gb.link(g_inv, None, golden_f, "Value")
    gb.set_val(golden_f, "Min", "0.0")
    gb.set_val(golden_f, "Max", "1.0")

    # Sun pitch (-6..-44 deg by day, -28 deg moonlight at night) & yaw sweeping smoothly east->west
    is_day = gb.math_op("KismetMathLibrary.GreaterEqual_DoubleDouble", (sin_el, None), 0.0, 960, 3660)
    dp_mul = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sin_el, None), -38.0, 1140, 3660)
    dp_day = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (dp_mul, None), 6.0, 1300, 3660)
    sun_pitch = gb.node("KismetMathLibrary.SelectFloat", 1480, 3660)
    gb.link(dp_day, None, sun_pitch, "A")
    gb.set_val(sun_pitch, "B", "-28.0")
    gb.link(is_day, None, sun_pitch, "bPickA")

    sy_mul = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (h_sub, None), 15.0, 1140, 3760)
    sun_yaw = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (sy_mul, None), 127.5, 1300, 3760)  # -15 at 13:30
    mk_srot = gb.node("KismetMathLibrary.MakeRotator", 1660, 3660)
    gb.link(sun_pitch, None, mk_srot, "Pitch")
    gb.link(sun_yaw, None, mk_srot, "Yaw")

    g_wdim = gb.get_var("CurWeatherDim", 1660, 3780)
    g_lf_a = gb.get_var("LightningFlash", 1660, 3860)
    g_cc_a = gb.get_var("CurCloudCov", 1660, 3940)
    g_cd_a = gb.get_var("CurCloudDens", 1660, 4020)
    g_fd_a = gb.get_var("CurFogDens", 1660, 4100)
    g_fe_a = gb.get_var("CurFogExt", 1660, 4180)
    g_rn_a = gb.get_var("CurRain", 1660, 4260)

    # Combined illumination factors
    sun_base_int = gb.node("KismetMathLibrary.Lerp", 1880, 3400)
    gb.set_val(sun_base_int, "A", "0.55")   # moonlight
    gb.set_val(sun_base_int, "B", "8.0")    # crisp daylight (matches default 8.0)
    gb.link(day_f, None, sun_base_int, "Alpha")
    sun_wd = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sun_base_int, None), (g_wdim, "CurWeatherDim"), 2060, 3400)
    lf_sun = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_lf_a, "LightningFlash"), 12.0, 2060, 3500)
    sun_int = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (sun_wd, None), (lf_sun, None), 2240, 3400)

    t_day_g = gb.node("KismetMathLibrary.Lerp", 1880, 3560)
    gb.set_val(t_day_g, "A", "5800.0")
    gb.set_val(t_day_g, "B", "3100.0")
    gb.link(golden_f, None, t_day_g, "Alpha")
    sun_temp = gb.node("KismetMathLibrary.Lerp", 2060, 3580)
    gb.set_val(sun_temp, "A", "9500.0")
    gb.link(t_day_g, None, sun_temp, "B")
    gb.link(day_f, None, sun_temp, "Alpha")

    # Apply DirectionalLight
    g_sun = gb.get_var("SunLight", 240, 3600)
    iv_sun = gb.node("KismetSystemLibrary.IsValid", 420, 3600)
    gb.link(g_sun, "SunLight", iv_sun, "Object")
    br_sun = gb.node("|IfThenElse", 480, 3260)
    gb.link(seq, "then_3", br_sun, None)
    gb.link(iv_sun, None, br_sun, "Condition")

    set_srot = gb.node("Actor.K2_SetActorRotation", 740, 3260)
    gb.link(g_sun, "SunLight", set_srot, "self")
    gb.link(mk_srot, None, set_srot, "NewRotation")
    gb.set_val(set_srot, "bTeleportPhysics", "false")
    sun_lc = gb.node("DirectionalLight.LightComponent", 740, 3360)
    gb.link(g_sun, "SunLight", sun_lc, "self")
    set_sint = gb.node("LightComponent.SetIntensity", 1040, 3260)
    gb.link(sun_lc, "LightComponent", set_sint, "self")
    gb.link(sun_int, None, set_sint, "NewIntensity")
    set_stmp = gb.node("LightComponent.SetTemperature", 1320, 3260)
    gb.link(sun_lc, "LightComponent", set_stmp, "self")
    gb.link(sun_temp, None, set_stmp, "NewTemperature")
    gb.link(br_sun, "then", set_srot, None)
    gb.flow(set_srot, set_sint, set_stmp)

    # Apply SkyLight (0.045 night .. 0.09 day * weather dim + flash)
    sky_b = gb.node("KismetMathLibrary.Lerp", 1880, 3720)
    gb.set_val(sky_b, "A", "0.045")
    gb.set_val(sky_b, "B", "0.09")
    gb.link(day_f, None, sky_b, "Alpha")
    sky_wd_m = gb.node("KismetMathLibrary.Lerp", 1880, 3800)
    gb.set_val(sky_wd_m, "A", "0.60")
    gb.set_val(sky_wd_m, "B", "1.0")
    gb.link(g_wdim, "CurWeatherDim", sky_wd_m, "Alpha")
    sky_wd = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sky_b, None), (sky_wd_m, None), 2060, 3720)
    lf_sky = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_lf_a, "LightningFlash"), 0.28, 2060, 3820)
    sky_int = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (sky_wd, None), (lf_sky, None), 2240, 3720)

    g_sky = gb.get_var("SkyLightActor", 1480, 3440)
    iv_sky = gb.node("KismetSystemLibrary.IsValid", 1640, 3440)
    gb.link(g_sky, "SkyLightActor", iv_sky, "Object")
    br_sky = gb.node("|IfThenElse", 1680, 3260)
    gb.link(set_stmp, None, br_sky, None)
    gb.link(br_sun, "else", br_sky, None)
    gb.link(iv_sky, None, br_sky, "Condition")
    sky_lc = gb.node("SkyLight.LightComponent", 1860, 3440)
    gb.link(g_sky, "SkyLightActor", sky_lc, "self")
    set_skyi = gb.node("SkyLightComponent.SetIntensity", 1960, 3260)
    gb.link(sky_lc, "LightComponent", set_skyi, "self")
    gb.link(sky_int, None, set_skyi, "NewIntensity")
    gb.link(br_sky, "then", set_skyi, None)

    # Apply SkyAtmosphere luminance factor (matches default (4.0, 4.95, 6.3) at 13:30 Clear!)
    sa_dr, sa_dg, sa_db = _lerp_color(gb, 0.22, 0.34, 0.72, 4.0, 4.95, 6.3, (day_f, None), 2460, 3420)
    sa_gr = _lerp_chan(gb, (sa_dr, None), 4.6, (golden_f, None), 2680, 3420)
    sa_gg = _lerp_chan(gb, (sa_dg, None), 2.55, (golden_f, None), 2680, 3500)
    sa_gb = _lerp_chan(gb, (sa_db, None), 1.85, (golden_f, None), 2680, 3580)
    sa_wscale = gb.node("KismetMathLibrary.Lerp", 2460, 3680)
    gb.set_val(sa_wscale, "A", "0.32")
    gb.set_val(sa_wscale, "B", "1.0")
    gb.link(g_wdim, "CurWeatherDim", sa_wscale, "Alpha")
    sa_lfr = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_lf_a, "LightningFlash"), 5.5, 2680, 3680)
    sa_lfb = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_lf_a, "LightningFlash"), 7.0, 2860, 3660)
    sa_mr = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sa_gr, None), (sa_wscale, None), 2860, 3420)
    sa_mg = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sa_gg, None), (sa_wscale, None), 2860, 3500)
    sa_mb = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (sa_gb, None), (sa_wscale, None), 2860, 3580)
    sa_r = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (sa_mr, None), (sa_lfr, None), 3020, 3420)
    sa_g = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (sa_mg, None), (sa_lfr, None), 3020, 3500)
    sa_b = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (sa_mb, None), (sa_lfb, None), 3020, 3580)
    mk_salum = gb.node("make LinearColor", 3200, 3460)
    gb.link(sa_r, None, mk_salum, "R")
    gb.link(sa_g, None, mk_salum, "G")
    gb.link(sa_b, None, mk_salum, "B")
    gb.set_val(mk_salum, "A", "1.0")

    g_sa = gb.get_var("SkyAtmosActor", 2220, 3440)
    iv_sa = gb.node("KismetSystemLibrary.IsValid", 2380, 3440)
    gb.link(g_sa, "SkyAtmosActor", iv_sa, "Object")
    br_sa = gb.node("|IfThenElse", 2280, 3260)
    gb.link(set_skyi, None, br_sa, None)
    gb.link(br_sky, "else", br_sa, None)
    gb.link(iv_sa, None, br_sa, "Condition")
    sa_comp = gb.node("SkyAtmosphere.SkyAtmosphereComponent", 2440, 3360)
    gb.link(g_sa, "SkyAtmosActor", sa_comp, "self")
    set_sal = gb.node("SkyAtmosphereComponent.SetSkyLuminanceFactor", 2560, 3260)
    gb.link(sa_comp, "SkyAtmosphereComponent", set_sal, "self")
    gb.link(mk_salum, None, set_sal, "NewValue")
    gb.link(br_sa, "then", set_sal, None)

    # Apply ExponentialHeightFog
    fg_dr, fg_dg, fg_db = _lerp_color(gb, 0.08, 0.13, 0.24, 0.72, 0.80, 0.88, (day_f, None), 2460, 3860)
    fg_gr = _lerp_chan(gb, (fg_dr, None), 0.90, (golden_f, None), 2680, 3860)
    fg_gg = _lerp_chan(gb, (fg_dg, None), 0.62, (golden_f, None), 2680, 3940)
    fg_gb = _lerp_chan(gb, (fg_db, None), 0.45, (golden_f, None), 2680, 4020)
    fg_wm = gb.node("KismetMathLibrary.Lerp", 2680, 4120)
    gb.set_val(fg_wm, "A", "0.52")
    gb.set_val(fg_wm, "B", "1.0")
    gb.link(g_wdim, "CurWeatherDim", fg_wm, "Alpha")
    mk_fgc = gb.node("make LinearColor", 3020, 3900)
    gb.link(gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (fg_gr, None), (fg_wm, None), 2860, 3860), None, mk_fgc, "R")
    gb.link(gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (fg_gg, None), (fg_wm, None), 2860, 3940), None, mk_fgc, "G")
    gb.link(gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (fg_gb, None), (fg_wm, None), 2860, 4020), None, mk_fgc, "B")
    gb.set_val(mk_fgc, "A", "1.0")

    g_fg = gb.get_var("HeightFogActor", 2820, 3440)
    iv_fg = gb.node("KismetSystemLibrary.IsValid", 2980, 3440)
    gb.link(g_fg, "HeightFogActor", iv_fg, "Object")
    br_fg = gb.node("|IfThenElse", 2880, 3260)
    gb.link(set_sal, None, br_fg, None)
    gb.link(br_sa, "else", br_fg, None)
    gb.link(iv_fg, None, br_fg, "Condition")
    fg_c = gb.node("ExponentialHeightFog.Component", 3040, 3360)
    gb.link(g_fg, "HeightFogActor", fg_c, "self")
    set_fd = gb.node("ExponentialHeightFogComponent.SetFogDensity", 3160, 3260)
    gb.link(fg_c, "Component", set_fd, "self")
    gb.link(g_fd_a, "CurFogDens", set_fd, "Value")
    set_fe = gb.node("ExponentialHeightFogComponent.SetVolumetricFogExtinctionScale", 3440, 3260)
    gb.link(fg_c, "Component", set_fe, "self")
    gb.link(g_fe_a, "CurFogExt", set_fe, "NewValue")
    set_fc = gb.node("ExponentialHeightFogComponent.SetFogInscatteringColor", 3740, 3260)
    gb.link(fg_c, "Component", set_fc, "self")
    gb.link(mk_fgc, None, set_fc, "Value")
    gb.link(br_fg, "then", set_fd, None)
    gb.flow(set_fd, set_fe, set_fc)

    # Update MPC_PoolCoreEnv parameters (global shader control for water raindrop ripples, ocean, clouds, rain curtains)
    g_mpc = gb.get_var("EnvMPC", 3980, 3440)
    def set_mpc_s(pname, src_tuple, x_exec):
        n = gb.node("KismetMaterialLibrary.SetScalarParameterValue", x_exec, 3260)
        gb.link(g_mpc, "EnvMPC", n, "Collection")
        gb.set_val(n, "ParameterName", pname)
        gb.link(src_tuple[0], src_tuple[1], n, "ParameterValue")
        return n

    def set_mpc_v(pname, col_node, x_exec):
        n = gb.node("KismetMaterialLibrary.SetVectorParameterValue", x_exec, 3260)
        gb.link(g_mpc, "EnvMPC", n, "Collection")
        gb.set_val(n, "ParameterName", pname)
        gb.link(col_node, None, n, "ParameterValue")
        return n

    oc_es = gb.node("KismetMathLibrary.Lerp", 3600, 3680)
    gb.set_val(oc_es, "A", "0.14")
    gb.set_val(oc_es, "B", "1.0")
    gb.link(day_f, None, oc_es, "Alpha")
    oc_wm = gb.node("KismetMathLibrary.Lerp", 3600, 3820)
    gb.set_val(oc_wm, "A", "0.42")
    gb.set_val(oc_wm, "B", "1.0")
    gb.link(g_wdim, "CurWeatherDim", oc_wm, "Alpha")
    oc_es_fin = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (oc_es, None), (oc_wm, None), 3780, 3720)

    # CloudTint & OceanTint
    ct_dr, ct_dg, ct_db = _lerp_color(gb, 0.16, 0.22, 0.36, 1.0, 1.0, 1.0, (day_f, None), 3360, 3960)
    ct_gr = _lerp_chan(gb, (ct_dr, None), 1.18, (golden_f, None), 3560, 3960)
    ct_gg = _lerp_chan(gb, (ct_dg, None), 0.72, (golden_f, None), 3560, 4040)
    ct_gb = _lerp_chan(gb, (ct_db, None), 0.50, (golden_f, None), 3560, 4120)
    ct_wm = gb.node("KismetMathLibrary.Lerp", 3560, 4220)
    gb.set_val(ct_wm, "A", "0.42")
    gb.set_val(ct_wm, "B", "1.0")
    gb.link(g_wdim, "CurWeatherDim", ct_wm, "Alpha")
    mk_ct = gb.node("make LinearColor", 3940, 3980)
    gb.link(gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (ct_gr, None), (ct_wm, None), 3760, 3960), None, mk_ct, "R")
    gb.link(gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (ct_gg, None), (ct_wm, None), 3760, 4040), None, mk_ct, "G")
    gb.link(gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (ct_gb, None), (ct_wm, None), 3760, 4120), None, mk_ct, "B")
    gb.set_val(mk_ct, "A", "1.0")

    ot_dr, ot_dg, ot_db = _lerp_color(gb, 0.14, 0.24, 0.42, 1.0, 1.0, 1.0, (day_f, None), 3940, 4180)
    ot_gr = _lerp_chan(gb, (ot_dr, None), 1.15, (golden_f, None), 4140, 4180)
    ot_gg = _lerp_chan(gb, (ot_dg, None), 0.78, (golden_f, None), 4140, 4260)
    ot_gb = _lerp_chan(gb, (ot_db, None), 0.62, (golden_f, None), 4140, 4340)
    mk_ot = gb.node("make LinearColor", 4340, 4200)
    gb.link(ot_gr, None, mk_ot, "R")
    gb.link(ot_gg, None, mk_ot, "G")
    gb.link(ot_gb, None, mk_ot, "B")
    gb.set_val(mk_ot, "A", "1.0")

    m_rn = set_mpc_s("RainIntensity", (g_rn_a, "CurRain"), 4040)
    m_cc = set_mpc_s("CloudCoverage", (g_cc_a, "CurCloudCov"), 4320)
    m_cd = set_mpc_s("CloudDensityScale", (g_cd_a, "CurCloudDens"), 4600)
    m_oe = set_mpc_s("OceanEmissiveScale", (oc_es_fin, None), 4880)
    m_lf = set_mpc_s("LightningFlash", (g_lf_a, "LightningFlash"), 5160)
    m_ct = set_mpc_v("CloudTint", mk_ct, 5440)
    m_ot = set_mpc_v("OceanTint", mk_ot, 5720)
    gb.link(set_fc, None, m_rn, None)
    gb.link(br_fg, "else", m_rn, None)
    gb.flow(m_rn, m_cc, m_cd, m_oe, m_lf, m_ct, m_ot)

    # Scale all 16 interior/skylight/window RectLights smoothly (day/night + weather + storm lightning)
    rl_d = gb.node("KismetMathLibrary.Lerp", 4600, 3680)
    gb.set_val(rl_d, "A", "0.24")   # calm moonlit interior bounce
    gb.set_val(rl_d, "B", "1.0")
    gb.link(day_f, None, rl_d, "Alpha")
    rl_w = gb.node("KismetMathLibrary.Lerp", 4600, 3760)
    gb.set_val(rl_w, "A", "0.42")   # overcast/rainy moody interior
    gb.set_val(rl_w, "B", "1.0")
    gb.link(g_wdim, "CurWeatherDim", rl_w, "Alpha")
    rl_dw = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (rl_d, None), (rl_w, None), 4780, 3700)
    rl_lf = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_lf_a, "LightningFlash"), 1.35, 4780, 3780)
    rl_scale = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (rl_dw, None), (rl_lf, None), 4940, 3720)

    prev_rl = [(m_ot, None)]
    for i in range(ENV_RECT_LIGHT_COUNT):
        bx = 6020 + i * 520
        grl = gb.get_var(f"RectLight_{i:02d}", bx, 3440)
        gbi = gb.get_var(f"BaseInt_{i:02d}", bx + 180, 3520)
        iv = gb.node("KismetSystemLibrary.IsValid", bx + 160, 3440)
        gb.link(grl, f"RectLight_{i:02d}", iv, "Object")
        br = gb.node("|IfThenElse", bx, 3260)
        for pn, pp in prev_rl:
            gb.link(pn, pp, br, None)
        gb.link(iv, None, br, "Condition")
        rc = gb.node("RectLight.RectLightComponent", bx + 180, 3360)
        gb.link(grl, f"RectLight_{i:02d}", rc, "self")
        mul_i = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (gbi, f"BaseInt_{i:02d}"), (rl_scale, None), bx + 320, 3520)
        si = gb.node("LightComponent.SetIntensity", bx + 260, 3200)
        gb.link(rc, "RectLightComponent", si, "self")
        gb.link(mul_i, None, si, "NewIntensity")
        st = gb.node("LightComponent.SetTemperature", bx + 380, 3200)
        gb.link(rc, "RectLightComponent", st, "self")
        gb.link(sun_temp, None, st, "NewTemperature")
        gb.link(br, "then", si, None)
        gb.flow(si, st)
        prev_rl = [(st, None), (br, "else")]

    # ---- SEQ 4: Dynamic Indoor/Outdoor Rain Audio Crossfade ----
    g_pc_r = gb.node("GameplayStatics.GetPlayerCharacter", 480, 4800)
    gb.set_val(g_pc_r, "PlayerIndex", "0")
    iv_pcr = gb.node("KismetSystemLibrary.IsValid", 700, 4800)
    gb.link(g_pc_r, "ReturnValue", iv_pcr, "Object")
    br_pcr = gb.node("|IfThenElse", 720, 4640)
    gb.link(seq, "then_4", br_pcr, None)
    gb.link(iv_pcr, None, br_pcr, "Condition")

    pc_loc = gb.node("Actor.K2_GetActorLocation", 960, 4800)
    gb.link(g_pc_r, "ReturnValue", pc_loc, "self")
    brk_p = gb.node("KismetMathLibrary.BreakVector", 1180, 4800)
    gb.link(pc_loc, None, brk_p, "InVec")
    sky_zm = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (brk_p, "Z"), 360.0, 1360, 4800)
    sky_zd = gb.math_op("KismetMathLibrary.Divide_DoubleDouble", (sky_zm, None), 200.0, 1520, 4800)
    sky_a = gb.node("KismetMathLibrary.FClamp", 1680, 4800)
    gb.link(sky_zd, None, sky_a, "Value")
    gb.set_val(sky_a, "Min", "0.0")
    gb.set_val(sky_a, "Max", "1.0")

    g_rn_b = gb.get_var("CurRain", 1680, 4920)
    ro_scale = gb.node("KismetMathLibrary.Lerp", 1880, 4800)
    gb.set_val(ro_scale, "A", "0.14")
    gb.set_val(ro_scale, "B", "0.95")
    gb.link(sky_a, None, ro_scale, "Alpha")
    ro_mul = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_rn_b, "CurRain"), (ro_scale, None), 2060, 4800)
    ro_vol = gb.math_op("KismetMathLibrary.FMax", (ro_mul, None), 0.0001, 2240, 4800)

    ri_scale = gb.node("KismetMathLibrary.Lerp", 1880, 4940)
    gb.set_val(ri_scale, "A", "0.82")
    gb.set_val(ri_scale, "B", "0.20")
    gb.link(sky_a, None, ri_scale, "Alpha")
    ri_mul = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (g_rn_b, "CurRain"), (ri_scale, None), 2060, 4940)
    ri_vol = gb.math_op("KismetMathLibrary.FMax", (ri_mul, None), 0.0001, 2240, 4940)

    g_roc = gb.get_var("RainOutComp", 960, 4640)
    iv_roc = gb.node("KismetSystemLibrary.IsValid", 1140, 4640)
    gb.link(g_roc, "RainOutComp", iv_roc, "Object")
    br_roc = gb.node("|IfThenElse", 1200, 4640)
    gb.link(br_pcr, "then", br_roc, None)
    gb.link(iv_roc, None, br_roc, "Condition")
    set_rov = gb.node("AudioComponent.SetVolumeMultiplier", 1480, 4640)
    gb.link(g_roc, "RainOutComp", set_rov, "self")
    gb.link(ro_vol, None, set_rov, "NewVolumeMultiplier")
    gb.link(br_roc, "then", set_rov, None)

    g_ric = gb.get_var("RainInComp", 1760, 4640)
    iv_ric = gb.node("KismetSystemLibrary.IsValid", 1940, 4640)
    gb.link(g_ric, "RainInComp", iv_ric, "Object")
    br_ric = gb.node("|IfThenElse", 2000, 4640)
    gb.link(set_rov, None, br_ric, None)
    gb.link(br_roc, "else", br_ric, None)
    gb.link(iv_ric, None, br_ric, "Condition")
    set_riv = gb.node("AudioComponent.SetVolumeMultiplier", 2280, 4640)
    gb.link(g_ric, "RainInComp", set_riv, "self")
    gb.link(ri_vol, None, set_riv, "NewVolumeMultiplier")
    gb.link(br_ric, "then", set_riv, None)

    compile_and_save_bp(bp)
    return bp


def create_bp_poolcore_hud(bp_env, bp_feat=None):
    ensure_dir(BP_PATH)
    full_path = f"{BP_PATH}/BP_PoolCoreHUD"
    delete_if_exists(full_path)

    bp = bpt.create(BP_PATH, "BP_PoolCoreHUD", unreal.HUD)
    if bp is None:
        raise RuntimeError("Failed to create BP_PoolCoreHUD")

    env_pfx = f"{BP_PATH}/BP_EnvironmentController"
    feat_pfx = f"{BP_PATH}/BP_PoolCoreFeatures"
    add_var(bp, "EnvCtrl", f"{env_pfx} Object Reference", None, "HUDState")
    if bp_feat is not None:
        add_var(bp, "FeatCtrl", f"{feat_pfx} Object Reference", None, "HUDState")
    bpt.compile_blueprint(bp, False)

    ev_graph = bel.find_event_graph(bp)
    gb = GraphBuilder(bp, ev_graph)

    ev_hud = gb.event("ReceiveDrawHUD", 0, 0)
    vp_w = (ev_hud, "SizeX")
    vp_h = (ev_hud, "SizeY")

    g_ec = gb.get_var("EnvCtrl", 200, 180)
    iv_ec = gb.node("KismetSystemLibrary.IsValid", 380, 180)
    gb.link(g_ec, "EnvCtrl", iv_ec, "Object")
    br_ec = gb.node("|IfThenElse", 360, 0)
    gb.link(ev_hud, "then", br_ec, None)
    gb.link(iv_ec, None, br_ec, "Condition")

    # Lazy-find BP_EnvironmentController once
    find_ec = gb.node("GameplayStatics.GetActorOfClass", 620, 120)
    gb.set_val(find_ec, "ActorClass", bp_env.generated_class().get_path_name())
    cast_ec = gb.node(f"cast {env_pfx}", 900, 120)
    gb.link(find_ec, "ReturnValue", cast_ec, "Object")
    cast_out_pin = str(pin_lib.get_pin_name(bel.list_output_pins(cast_ec)[2]))
    s_ec = gb.set_var("EnvCtrl", 1180, 120)
    gb.link(cast_ec, cast_out_pin, s_ec, "EnvCtrl")
    gb.link(br_ec, "else", find_ec, None)
    gb.flow(find_ec, cast_ec, s_ec)

    # Lazy-find BP_PoolCoreFeatures once (optional)
    after_find = [(br_ec, "then"), (s_ec, None)]
    g_fc = None
    if bp_feat is not None:
        g_fc = gb.get_var("FeatCtrl", 1420, 180)
        iv_fc = gb.node("KismetSystemLibrary.IsValid", 1580, 180)
        gb.link(g_fc, "FeatCtrl", iv_fc, "Object")
        br_fc = gb.node("|IfThenElse", 1420, 0)
        for pn, pp in after_find:
            gb.link(pn, pp, br_fc, None)
        gb.link(iv_fc, None, br_fc, "Condition")
        find_fc = gb.node("GameplayStatics.GetActorOfClass", 1680, 120)
        gb.set_val(find_fc, "ActorClass", bp_feat.generated_class().get_path_name())
        cast_fc = gb.node(f"cast {feat_pfx}", 1960, 120)
        gb.link(find_fc, "ReturnValue", cast_fc, "Object")
        fc_out_pin = str(pin_lib.get_pin_name(bel.list_output_pins(cast_fc)[2]))
        s_fc = gb.set_var("FeatCtrl", 2240, 120)
        gb.link(cast_fc, fc_out_pin, s_fc, "FeatCtrl")
        gb.link(br_fc, "else", find_fc, None)
        gb.flow(find_fc, cast_fc, s_fc)
        after_find = [(br_fc, "then"), (s_fc, None)]

    def cat(a, b, x, y):
        n = gb.node("KismetStringLibrary.Concat_StrStr", x, y)
        if isinstance(a, tuple):
            gb.link(a[0], a[1], n, "A")
        else:
            gb.set_val(n, "A", a)
        if isinstance(b, tuple):
            gb.link(b[0], b[1], n, "B")
        else:
            gb.set_val(n, "B", b)
        return n

    def sel_str_n(idx_src, items, x, y):
        cur = None
        for i, txt in enumerate(items):
            if cur is None:
                cur = txt
            else:
                eq = gb.math_op("KismetMathLibrary.EqualEqual_IntInt", idx_src, i, x, y + i * 50)
                ss = gb.node("KismetMathLibrary.SelectString", x + 160, y + i * 50)
                gb.set_val(ss, "A", txt)
                if isinstance(cur, str):
                    gb.set_val(ss, "B", cur)
                else:
                    gb.link(cur, None, ss, "B")
                gb.link(eq, None, ss, "bPickA")
                cur = ss
        return cur

    # Read EnvCtrl values
    g_show = gb.get_var("ShowHUD", 820, 260, prefix=env_pfx)
    gb.link(g_ec, "EnvCtrl", g_show, "self")
    g_tod = gb.get_var("TimeOfDay", 820, 320, prefix=env_pfx)
    gb.link(g_ec, "EnvCtrl", g_tod, "self")
    g_wi = gb.get_var("WeatherIndex", 820, 440, prefix=env_pfx)
    gb.link(g_ec, "EnvCtrl", g_wi, "self")
    g_auto = gb.get_var("bAutoCycleTime", 820, 560, prefix=env_pfx)
    gb.link(g_ec, "EnvCtrl", g_auto, "self")

    # Format HH:MM
    hr_fl = gb.node("KismetMathLibrary.FFloor", 1040, 320)
    gb.link(g_tod, "TimeOfDay", hr_fl, "A")
    frac = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (g_tod, "TimeOfDay"), (hr_fl, None), 1200, 380)
    mn_f = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (frac, None), 60.0, 1360, 380)
    mn_fl = gb.node("KismetMathLibrary.FFloor", 1520, 380)
    gb.link(mn_f, None, mn_fl, "A")

    hr_s = gb.node("KismetStringLibrary.Conv_IntToString", 1220, 280)
    gb.link(hr_fl, None, hr_s, "InInt")
    hr_lt10 = gb.math_op("KismetMathLibrary.Less_IntInt", (hr_fl, None), 10, 1220, 340)
    hr_pad = cat("0", (hr_s, None), 1380, 280)
    hr_fmt = gb.node("KismetMathLibrary.SelectString", 1540, 280)
    gb.link(hr_pad, None, hr_fmt, "A")
    gb.link(hr_s, None, hr_fmt, "B")
    gb.link(hr_lt10, None, hr_fmt, "bPickA")

    mn_s = gb.node("KismetStringLibrary.Conv_IntToString", 1700, 380)
    gb.link(mn_fl, None, mn_s, "InInt")
    mn_lt10 = gb.math_op("KismetMathLibrary.Less_IntInt", (mn_fl, None), 10, 1700, 440)
    mn_pad = cat("0", (mn_s, None), 1860, 380)
    mn_fmt = gb.node("KismetMathLibrary.SelectString", 2020, 380)
    gb.link(mn_pad, None, mn_fmt, "A")
    gb.link(mn_s, None, mn_fmt, "B")
    gb.link(mn_lt10, None, mn_fmt, "bPickA")

    w_str = _sel4_str(gb, (g_wi, "WeatherIndex"), "CLEAR", "OVERCAST", "RAIN", "STORM", 1040, 500)
    mode_s = gb.node("KismetMathLibrary.SelectString", 1040, 680)
    gb.set_val(mode_s, "A", "AUTO")
    gb.set_val(mode_s, "B", "MANUAL")
    gb.link(g_auto, "bAutoCycleTime", mode_s, "bPickA")
    time_hhmm = cat((hr_fmt, None), (cat(":", (mn_fmt, None), 2360, 280), None), 2200, 280)

    # Helper to draw normal top-left HUD card
    def draw_normal_hud(in_nodes, light_str_src, x0, y0):
        l1 = cat((cat((cat((cat("TIME ", (time_hhmm, None), x0, y0 + 260), None), "  |  WEATHER: ", x0 + 160, y0 + 260), None), (w_str, None), x0 + 320, y0 + 260), None), "  |  ", x0 + 480, y0 + 260)
        l1 = cat((l1, None), (mode_s, None), x0 + 640, y0 + 260)
        if light_str_src is not None:
            l1 = cat((cat((l1, None), "  |  LIGHT: ", x0 + 800, y0 + 260), None), light_str_src, x0 + 960, y0 + 260)

        rect_bg = gb.node("HUD.DrawRect", x0, y0)
        gb.set_val(rect_bg, "RectColor", "(R=0.03,G=0.05,B=0.09,A=0.62)")
        gb.set_val(rect_bg, "ScreenX", "20.0")
        gb.set_val(rect_bg, "ScreenY", "20.0")
        gb.set_val(rect_bg, "ScreenW", "560.0")
        gb.set_val(rect_bg, "ScreenH", "82.0")
        for pn, pp in in_nodes:
            gb.link(pn, pp, rect_bg, None)

        rect_bar = gb.node("HUD.DrawRect", x0 + 260, y0)
        gb.set_val(rect_bar, "RectColor", "(R=0.38,G=0.78,B=0.90,A=0.88)")
        gb.set_val(rect_bar, "ScreenX", "20.0")
        gb.set_val(rect_bar, "ScreenY", "20.0")
        gb.set_val(rect_bar, "ScreenW", "560.0")
        gb.set_val(rect_bar, "ScreenH", "2.5")

        t1 = gb.node("HUD.DrawText", x0 + 520, y0)
        gb.link(l1, None, t1, "Text")
        gb.set_val(t1, "TextColor", "(R=0.95,G=0.98,B=1.0,A=0.98)")
        gb.set_val(t1, "ScreenX", "34.0")
        gb.set_val(t1, "ScreenY", "29.0")
        gb.set_val(t1, "Scale", "1.08")
        gb.set_val(t1, "bScalePosition", "false")

        t2 = gb.node("HUD.DrawText", x0 + 780, y0)
        gb.set_val(t2, "Text", "[T] Time  [ / ] Scrub  [Y] Weather  [P] Auto  [F] Light  [C] Photo")
        gb.set_val(t2, "TextColor", "(R=0.76,G=0.84,B=0.90,A=0.92)")
        gb.set_val(t2, "ScreenX", "34.0")
        gb.set_val(t2, "ScreenY", "53.0")
        gb.set_val(t2, "Scale", "0.86")
        gb.set_val(t2, "bScalePosition", "false")

        t3 = gb.node("HUD.DrawText", x0 + 1040, y0)
        gb.set_val(t3, "Text", "[Shift] Slow  [Ctrl] Crouch  [H] Hide  [Esc/Tab] Menu")
        gb.set_val(t3, "TextColor", "(R=0.66,G=0.76,B=0.84,A=0.86)")
        gb.set_val(t3, "ScreenX", "34.0")
        gb.set_val(t3, "ScreenY", "73.0")
        gb.set_val(t3, "Scale", "0.84")
        gb.set_val(t3, "bScalePosition", "false")

        gb.flow(rect_bg, rect_bar, t1, t2, t3)

    if bp_feat is None:
        br_show = gb.node("|IfThenElse", 2600, 0)
        for pn, pp in after_find:
            gb.link(pn, pp, br_show, None)
        gb.link(g_show, "ShowHUD", br_show, "Condition")
        draw_normal_hud([(br_show, "then")], None, 2900, 0)
        compile_and_save_bp(bp)
        return bp

    # Read FeatCtrl state
    g_mopen = gb.get_var("bMenuOpen", 2520, 420, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_mopen, "self")
    g_mi = gb.get_var("MenuIndex", 2520, 500, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_mi, "self")
    g_fl = gb.get_var("bFlashlightOn", 2520, 580, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_fl, "self")
    g_pm = gb.get_var("bPhotoMode", 2520, 660, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_pm, "self")
    g_pfov = gb.get_var("PhotoFOV", 2520, 740, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_pfov, "self")
    g_pdof = gb.get_var("bPhotoDoF", 2520, 820, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_pdof, "self")
    g_phint = gb.get_var("bShowPhotoHint", 2520, 900, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_phint, "self")
    g_vi = gb.get_var("MasterVolumeIdx", 2520, 980, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_vi, "self")
    g_si = gb.get_var("MouseSensIdx", 2520, 1060, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_si, "self")
    g_qi = gb.get_var("QualityIdx", 2520, 1140, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_qi, "self")
    g_ti = gb.get_var("TeleportIdx", 2520, 1220, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_ti, "self")
    g_tp_i = gb.get_var("TimePresetIndex", 2520, 1300, prefix=env_pfx)
    gb.link(g_ec, "EnvCtrl", g_tp_i, "self")
    g_wc_f = gb.get_var("WaterCtrl", 2520, 1380, prefix=feat_pfx)
    gb.link(g_fc, "FeatCtrl", g_wc_f, "self")
    g_bob_f = gb.get_var("bCameraBobEnabled", 2720, 1380, prefix=f"{BP_PATH}/BP_PoolWaterController")
    gb.link(g_wc_f, "WaterCtrl", g_bob_f, "self")

    light_s = gb.node("KismetMathLibrary.SelectString", 2820, 580)
    gb.set_val(light_s, "A", "ON")
    gb.set_val(light_s, "B", "OFF")
    gb.link(g_fl, "bFlashlightOn", light_s, "bPickA")

    # ---- Branch 1: Settings Menu Open ----
    br_menu = gb.node("|IfThenElse", 2780, 0)
    for pn, pp in after_find:
        gb.link(pn, pp, br_menu, None)
    gb.link(g_mopen, "bMenuOpen", br_menu, "Condition")

    vp_wf = gb.node("KismetMathLibrary.Conv_IntToDouble", 2920, -260)
    gb.link(vp_w[0], vp_w[1], vp_wf, "InInt")
    vp_hf = gb.node("KismetMathLibrary.Conv_IntToDouble", 2920, -180)
    gb.link(vp_h[0], vp_h[1], vp_hf, "InInt")
    half_w = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (vp_wf, None), 0.5, 3080, -260)
    half_h = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (vp_hf, None), 0.5, 3080, -180)
    mx0 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (half_w, None), 260.0, 3240, -260)
    my0 = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (half_h, None), 210.0, 3240, -180)
    mx_txt = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (mx0, None), 28.0, 3420, -260)
    mx_bar = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (mx0, None), 14.0, 3420, -340)

    # Full-screen dim backdrop
    m_dim = gb.node("HUD.DrawRect", 3060, -40)
    gb.set_val(m_dim, "RectColor", "(R=0.01,G=0.02,B=0.04,A=0.45)")
    gb.set_val(m_dim, "ScreenX", "0.0")
    gb.set_val(m_dim, "ScreenY", "0.0")
    gb.link(vp_wf, None, m_dim, "ScreenW")
    gb.link(vp_hf, None, m_dim, "ScreenH")

    m_bg = gb.node("HUD.DrawRect", 3300, -40)
    gb.set_val(m_bg, "RectColor", "(R=0.03,G=0.05,B=0.09,A=0.88)")
    gb.link(mx0, None, m_bg, "ScreenX")
    gb.link(my0, None, m_bg, "ScreenY")
    gb.set_val(m_bg, "ScreenW", "520.0")
    gb.set_val(m_bg, "ScreenH", "420.0")

    m_top = gb.node("HUD.DrawRect", 3540, -40)
    gb.set_val(m_top, "RectColor", "(R=0.38,G=0.78,B=0.90,A=0.95)")
    gb.link(mx0, None, m_top, "ScreenX")
    gb.link(my0, None, m_top, "ScreenY")
    gb.set_val(m_top, "ScreenW", "520.0")
    gb.set_val(m_top, "ScreenH", "3.0")

    # Active row highlight bar
    mi_f = gb.node("KismetMathLibrary.Conv_IntToDouble", 3540, -240)
    gb.link(g_mi, "MenuIndex", mi_f, "InInt")
    mi_yoff = gb.math_op("KismetMathLibrary.Multiply_DoubleDouble", (mi_f, None), 34.0, 3700, -240)
    hi_y1 = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (my0, None), 66.0, 3700, -160)
    hi_y = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (hi_y1, None), (mi_yoff, None), 3860, -200)
    m_hi = gb.node("HUD.DrawRect", 3780, -40)
    gb.set_val(m_hi, "RectColor", "(R=0.16,G=0.40,B=0.52,A=0.72)")
    gb.link(mx_bar, None, m_hi, "ScreenX")
    gb.link(hi_y, None, m_hi, "ScreenY")
    gb.set_val(m_hi, "ScreenW", "492.0")
    gb.set_val(m_hi, "ScreenH", "30.0")

    hdr_y = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (my0, None), 24.0, 3960, -120)
    m_hdr = gb.node("HUD.DrawText", 4020, -40)
    gb.set_val(m_hdr, "Text", "POOL CORE   |   SETTINGS")
    gb.set_val(m_hdr, "TextColor", "(R=0.88,G=0.96,B=1.0,A=0.98)")
    gb.link(mx_txt, None, m_hdr, "ScreenX")
    gb.link(hdr_y, None, m_hdr, "ScreenY")
    gb.set_val(m_hdr, "Scale", "1.22")
    gb.set_val(m_hdr, "bScalePosition", "false")

    # Format 9 row labels
    tp_s = _sel4_str(gb, (g_tp_i, "TimePresetIndex"), "DAWN 06:00", "NOON 13:30", "SUNSET 18:00", "NIGHT 23:30", 3000, 1180)
    vol_pct = gb.math_op("KismetMathLibrary.Multiply_IntInt", (g_vi, "MasterVolumeIdx"), 10, 3000, 980)
    vol_is = gb.node("KismetStringLibrary.Conv_IntToString", 3160, 1040)
    gb.link(vol_pct, None, vol_is, "InInt")
    vol_str = cat((vol_is, None), "%", 3320, 1040)
    sens_s = sel_str_n((g_si, "MouseSensIdx"), ["0.4x", "0.6x", "0.8x", "1.0x", "1.2x", "1.4x", "1.6x", "1.8x", "2.0x"], 3500, 880)
    bob_s = gb.node("KismetMathLibrary.SelectString", 3000, 1400)
    gb.set_val(bob_s, "A", "ON")
    gb.set_val(bob_s, "B", "OFF")
    gb.link(g_bob_f, "bCameraBobEnabled", bob_s, "bPickA")
    ql_s = _sel4_str(gb, (g_qi, "QualityIdx"), "LOW", "MEDIUM", "HIGH", "EPIC", 3000, 1500)
    tp_room_s = sel_str_n((g_ti, "TeleportIdx"), ["R1 HUB", "R2 OCEAN", "R3 TUNNEL", "R4 SKYLIGHTS", "R5 PLASTER", "R6 SKYPOOL", "R7 ECHODOME"], 3900, 880)

    row_exprs = [
        "RESUME   (Enter)",
        cat("TIME          <  ", (cat((tp_s, None), "  >", 4420, 560), None), 4260, 560),
        cat("WEATHER       <  ", (cat((w_str, None), "  >", 4420, 620), None), 4260, 620),
        cat("VOLUME        <  ", (cat((vol_str, None), "  >", 4420, 680), None), 4260, 680),
        cat("MOUSE SENS    <  ", (cat((sens_s, None), "  >", 4420, 740), None), 4260, 740),
        cat("CAMERA BOB    <  ", (cat((bob_s, None), "  >", 4420, 800), None), 4260, 800),
        cat("QUALITY       <  ", (cat((ql_s, None), "  >", 4420, 860), None), 4260, 860),
        cat("TELEPORT      <  ", (cat((tp_room_s, None), "  >  (Enter)", 4420, 920), None), 4260, 920),
        "QUIT GAME   (Enter)",
    ]

    gb.link(br_menu, "then", m_dim, None)
    menu_chain = [m_dim, m_bg, m_top, m_hi, m_hdr]
    for r_i, r_val in enumerate(row_exprs):
        ry = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (my0, None), 72.0 + r_i * 34.0, 4280 + r_i * 200, -180)
        rt = gb.node("HUD.DrawText", 4280 + r_i * 220, -40)
        if isinstance(r_val, str):
            gb.set_val(rt, "Text", r_val)
        else:
            gb.link(r_val, None, rt, "Text")
        gb.set_val(rt, "TextColor", "(R=0.92,G=0.96,B=1.0,A=0.96)")
        gb.link(mx_txt, None, rt, "ScreenX")
        gb.link(ry, None, rt, "ScreenY")
        gb.set_val(rt, "Scale", "1.02")
        gb.set_val(rt, "bScalePosition", "false")
        menu_chain.append(rt)

    ft_y = gb.math_op("KismetMathLibrary.Add_DoubleDouble", (my0, None), 388.0, 6280, -180)
    m_ft = gb.node("HUD.DrawText", 6300, -40)
    gb.set_val(m_ft, "Text", "[W/S] Move   [A/D] Adjust   [Enter] Select   [Esc/Tab] Close")
    gb.set_val(m_ft, "TextColor", "(R=0.68,G=0.78,B=0.86,A=0.90)")
    gb.link(mx_txt, None, m_ft, "ScreenX")
    gb.link(ft_y, None, m_ft, "ScreenY")
    gb.set_val(m_ft, "Scale", "0.84")
    gb.set_val(m_ft, "bScalePosition", "false")
    menu_chain.append(m_ft)
    gb.flow(*menu_chain)

    # ---- Branch 2: Photo Mode Bar ----
    br_pm = gb.node("|IfThenElse", 2780, 260)
    gb.link(br_menu, "else", br_pm, None)
    gb.link(g_pm, "bPhotoMode", br_pm, "Condition")

    br_phint = gb.node("|IfThenElse", 3040, 260)
    gb.link(br_pm, "then", br_phint, None)
    gb.link(g_phint, "bShowPhotoHint", br_phint, "Condition")

    fov_i = gb.node("KismetMathLibrary.FFloor", 3040, 420)
    gb.link(g_pfov, "PhotoFOV", fov_i, "A")
    fov_is = gb.node("KismetStringLibrary.Conv_IntToString", 3180, 420)
    gb.link(fov_i, None, fov_is, "InInt")
    dof_s = gb.node("KismetMathLibrary.SelectString", 3180, 490)
    gb.set_val(dof_s, "A", "ON")
    gb.set_val(dof_s, "B", "OFF")
    gb.link(g_pdof, "bPhotoDoF", dof_s, "bPickA")
    p_line = cat("PHOTO MODE  |  FOV ", (fov_is, None), 3340, 420)
    p_line = cat((p_line, None), "  |  DOF ", 3500, 420)
    p_line = cat((p_line, None), (dof_s, None), 3660, 420)
    p_line = cat((p_line, None), "  |  [Q/E] Zoom  [Z] DoF  [H] Clean  [C] Exit", 3820, 420)

    py_bar = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (vp_hf, None), 56.0, 3260, 340)
    py_txt = gb.math_op("KismetMathLibrary.Subtract_DoubleDouble", (vp_hf, None), 47.0, 3420, 340)
    p_bg = gb.node("HUD.DrawRect", 3340, 240)
    gb.set_val(p_bg, "RectColor", "(R=0.03,G=0.05,B=0.09,A=0.58)")
    gb.set_val(p_bg, "ScreenX", "20.0")
    gb.link(py_bar, None, p_bg, "ScreenY")
    gb.set_val(p_bg, "ScreenW", "640.0")
    gb.set_val(p_bg, "ScreenH", "34.0")
    p_tx = gb.node("HUD.DrawText", 3620, 240)
    gb.link(p_line, None, p_tx, "Text")
    gb.set_val(p_tx, "TextColor", "(R=0.92,G=0.97,B=1.0,A=0.95)")
    gb.set_val(p_tx, "ScreenX", "34.0")
    gb.link(py_txt, None, p_tx, "ScreenY")
    gb.set_val(p_tx, "Scale", "0.90")
    gb.set_val(p_tx, "bScalePosition", "false")
    gb.link(br_phint, "then", p_bg, None)
    gb.flow(p_bg, p_tx)

    # ---- Branch 3: Normal Top-Left HUD ----
    br_show = gb.node("|IfThenElse", 3040, 560)
    gb.link(br_pm, "else", br_show, None)
    gb.link(g_show, "ShowHUD", br_show, "Condition")
    draw_normal_hud([(br_show, "then")], (light_s, None), 3340, 560)

    compile_and_save_bp(bp)
    return bp


def attach_hud_to_gamemode(bp_hud):
    gm_path = "/Game/FirstPerson/Blueprints/BP_FirstPersonGameMode"
    gm = editor_lib.load_asset(gm_path)
    if gm is None:
        log(f"Warning: GameMode not found at {gm_path}")
        return False
    cdo = unreal.get_default_object(gm.generated_class())
    cdo.set_editor_property("hud_class", bp_hud.generated_class())
    bpt.compile_blueprint(gm, False)
    editor_lib.save_loaded_asset(gm)
    log(f"Attached BP_PoolCoreHUD to {gm_path}")
    return True
