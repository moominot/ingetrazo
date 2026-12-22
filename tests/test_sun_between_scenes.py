# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Marco Sumari Tellez and IngeTrazo contributors.
"""The sun travels between two scenes with the camera (core/sun.py
``sun_between``, views/scene_player.py): from the date and time of one to
those of the next, instead of jumping on arrival, without writing passing
times into the document."""
from __future__ import annotations

import math
import sys

import pytest
from PySide6.QtWidgets import QApplication

if QApplication.instance() is None:
    QApplication(sys.argv[:1])

from core.camera import OrbitCamera  # noqa: E402
from core.saved_views import SavedView, sun_on_the_way  # noqa: E402
from core.scene import Scene  # noqa: E402
from core.scene_animation import (Pose, Run, video_at,  # noqa: E402
                                  video_heading)
from core.sun import (ShadowSettings, scene_sun_direction,  # noqa: E402
                      sun_between, sun_changes)
from tests.test_scene_animation import _Clock, rig  # noqa: E402, F401

_app = QApplication.instance()


def _sh(hour=9, minute=0, month=6, day=21, enabled=True, darkness=0.5):
    # The fallback site is in Peru: an explicit zone keeps the hours plain.
    return ShadowSettings(enabled, month, day, hour, minute, darkness, -5)


def _own(scene, sh):
    """The sun the scene itself shows with ``sh``."""
    scene.shadows.__dict__.update(sh.__dict__)
    return scene_sun_direction(scene)


def _degrees(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    return math.degrees(math.acos(max(-1.0, min(1.0, dot))))


# ---- The sun on the way ---------------------------------------------------------
def test_each_end_is_exactly_the_scene_s_own_sun():
    scene = Scene()
    a, b = _sh(8, darkness=0.3), _sh(16, 30, month=12, day=3, darkness=0.7)
    for u, end in ((0.0, a), (1.0, b)):
        got = sun_between(scene, a, b, u)
        assert got.direction == pytest.approx(_own(scene, end), abs=1e-9)
        assert got.darkness == pytest.approx(end.darkness)


def test_a_low_sun_at_an_end_is_not_faded_there():
    scene = Scene()
    low = _sh(6, 20)
    d = _own(scene, low)
    assert d is not None and d[2] < math.sin(math.radians(3))
    assert sun_between(scene, low, _sh(12), 0.0).darkness == \
        pytest.approx(low.darkness)


def test_the_sun_follows_the_clock():
    scene = Scene()
    got = sun_between(scene, _sh(8), _sh(16), 0.5)
    assert got.direction == pytest.approx(_own(scene, _sh(12)), abs=1e-9)
    # In small even steps: no frame jumps.
    path = [sun_between(scene, _sh(8), _sh(16), i / 120).direction
            for i in range(121)]
    assert max(_degrees(p, q) for p, q in zip(path, path[1:])) < 1.5


def test_a_change_of_date_keeps_the_hour_and_does_not_step():
    scene = Scene()
    a, b = _sh(12, month=6, day=1), _sh(12, month=6, day=11)
    path = [sun_between(scene, a, b, i / 100).direction for i in range(101)]
    steps = [_degrees(p, q) for p, q in zip(path, path[1:])]
    assert max(steps) < 3 * (sum(steps) / len(steps)) + 1e-4


def test_the_date_goes_the_short_way_round_the_year():
    scene = Scene()
    got = sun_between(scene, _sh(12, month=12, day=22),
                      _sh(12, month=1, day=1), 0.5)
    assert _degrees(got.direction,
                    _own(scene, _sh(12, month=12, day=27))) < 0.5


def test_shadows_off_at_one_end_fade_with_the_sun_still():
    scene = Scene()
    off = _sh(18, enabled=False)
    mid = sun_between(scene, _sh(10, darkness=0.4), off, 0.5)
    assert mid.direction == pytest.approx(_own(scene, _sh(10)), abs=1e-9)
    assert mid.darkness == pytest.approx(0.7)
    assert sun_between(scene, _sh(10), off, 1.0).darkness == 1.0
    assert sun_between(scene, off, _sh(10), 0.0).darkness == 1.0


def test_towards_the_night_the_shadows_fade_before_the_sun_sets():
    scene = Scene()
    moments = [sun_between(scene, _sh(15), _sh(22), i / 400)
               for i in range(401)]
    set_at = next(i for i, m in enumerate(moments) if m.direction is None)
    assert moments[0].darkness == pytest.approx(0.5)
    assert moments[set_at - 1].darkness > 0.85
    assert all(m.direction is None for m in moments[set_at:])


def test_nothing_moves_between_equal_suns_or_without_shadows():
    scene = Scene()
    assert sun_between(scene, _sh(9), _sh(9), 0.5) is None
    assert not sun_changes(_sh(9, enabled=False), _sh(15, enabled=False))
    # A date that does not exist (a hand-edited file) casts nothing.
    bad = _sh(9, month=2, day=31)
    assert sun_between(scene, bad, _sh(9), 0.0).darkness == 1.0


def test_a_scene_older_than_shadow_settings_leaves_the_sun_alone():
    scene = Scene()
    scene.shadows.enabled = True
    view = SavedView("Vieja")
    assert view.shadows is None
    assert sun_on_the_way(scene, view, 0.5) is None


# ---- Where a run and a video are ------------------------------------------------
def test_heading_agrees_with_the_camera():
    poses = [Pose((x, 0.0, 0.0), 10.0, 0.0, 0.3) for x in (0, 10, 20)]
    run = Run(Pose((-10, 0, 0), 10.0, 0.0, 0.3), poses, 2.0, 1.0)
    for i in range(200):
        t = i * 0.1
        pose, _reached = run.at(t)
        to, u = run.heading(t)
        if to < 0:
            assert pose in poses
        else:
            start = poses[to - 1].target[0] if t >= 3.0 else -10.0
            assert pose.target[0] == pytest.approx(
                start + (poses[to].target[0] - start) * u)
    for i in range(100):
        t = i * 0.1
        pose, _reached = video_at(poses, 2.0, 1.0, t)
        to, u = video_heading(poses, 2.0, 1.0, t)
        if to < 0:
            assert pose in poses
        else:
            assert pose.target[0] == pytest.approx(10.0 * (to - 1 + u))
    assert video_heading(poses[:1], 2.0, 1.0, 5.0) == (-1, 0.0)


# ---- The player -------------------------------------------------------------------
def _view(name, sh, x=0.0):
    from PySide6.QtGui import QVector3D
    scene, cam = Scene(), OrbitCamera()
    scene.shadows.__dict__.update(sh.__dict__)
    cam.target = QVector3D(x, 0, 0)
    return SavedView.capture(name, scene, cam)


def test_a_glide_moves_the_sun_and_leaves_the_document_alone(rig):  # noqa: F811
    window, player, clock = rig
    vp = window.viewport
    vp.scene.shadows.__dict__.update(_sh(8).__dict__)
    kept, version = vp.scene.shadows.to_dict(), vp.scene.version
    player.glide_to(_view("Tarde", _sh(16), x=8.0), 2.0, lambda v: None)
    clock.now += 1.0
    player.tick()
    noon = sun_between(vp.scene, _sh(8), _sh(16), 0.5)
    assert vp.sun_moment.direction == pytest.approx(noon.direction)
    assert vp.scene.shadows.to_dict() == kept
    assert vp.scene.version == version
    player.stop()
    assert vp.sun_moment is None


def test_the_same_camera_at_another_hour_still_glides(rig):  # noqa: F811
    """A shadow study: one view, several hours."""
    window, player, clock = rig
    vp = window.viewport
    vp.scene.shadows.__dict__.update(_sh(8).__dict__)
    view = _view("Tarde", _sh(16))
    view.apply_camera(vp.camera)
    arrived = []
    assert player.glide_to(view, 2.0, arrived.append)
    clock.now += 2.5
    player.tick()
    assert arrived == [view] and vp.sun_moment is None
    view.apply_state(vp.scene)
    assert not player.glide_to(view, 2.0, arrived.append)


def test_a_run_takes_the_sun_from_scene_to_scene(rig):  # noqa: F811
    window, player, clock = rig
    vp = window.viewport
    views = [_view("A", _sh(8)), _view("B", _sh(12), x=5.0),
             _view("C", _sh(16), x=9.0)]
    vp.scene.saved_views = list(views)
    vp.scene.shadows.__dict__.update(_sh(8).__dict__)
    player.play(views, 0, 1.0, 1.0, lambda v: v.apply_state(vp.scene))
    seen = []
    for _ in range(11):
        clock.now += 0.5
        player.tick()
        seen.append(vp.sun_moment)
    still = [m is None for m in seen]
    # Glide to A (same sun), stay, glide to B (two frames), stay, to C, stay.
    assert still == ([True] * 3 + [False] * 2 + [True] * 2 + [False] * 2
                     + [True] * 2)
    assert seen[4].direction == pytest.approx(
        sun_between(vp.scene, _sh(8), _sh(12), 0.5).direction)
    assert seen[8].direction == pytest.approx(
        sun_between(vp.scene, _sh(12), _sh(16), 0.5).direction)


# ---- On screen ----------------------------------------------------------------------
@pytest.fixture
def shown():
    from PySide6.QtGui import QVector3D as V
    from views.main_window import MainWindow
    win = MainWindow()
    win.show()
    _app.processEvents()
    vp = win.viewport
    if getattr(vp, "_gl", None) is None or not vp.isValid():
        win._saved_version = vp.scene.version
        win.close()
        pytest.skip("no OpenGL context on this platform")
    vp.scene.mesh.add_face([V(0, 0, 0), V(8, 0, 0), V(8, 8, 0), V(0, 8, 0)])
    vp.scene.mesh.add_face([V(3, 3, 2), V(5, 3, 2), V(5, 5, 2), V(3, 5, 2)])
    vp.scene.version += 1
    vp.scene.shadows.__dict__.update(_sh(9).__dict__)
    yield win, vp
    vp.sun_moment = None
    win._saved_version = vp.scene.version
    win.close()


def _pixels(vp):
    image = vp.render_image(320, 240, overlays=False)
    return bytes(image.constBits())


def test_the_view_draws_the_passing_sun(shown):
    _win, vp = shown
    nine = _pixels(vp)
    vp.sun_moment = sun_between(vp.scene, _sh(9), _sh(15), 1.0)
    passing = _pixels(vp)
    assert passing != nine
    vp.sun_moment = None
    vp.scene.shadows.hour = 15
    assert _pixels(vp) == passing            # as the scene itself draws it
    # Faded out, the picture is the one without shadows.
    vp.sun_moment = sun_between(vp.scene, _sh(15), _sh(15, enabled=False), 1.0)
    faded = _pixels(vp)
    vp.sun_moment = None
    vp.scene.shadows.enabled = False
    assert _pixels(vp) == faded


# ---- The video --------------------------------------------------------------------
def test_a_video_moves_the_sun_and_puts_everything_back(tmp_path, monkeypatch):
    from PySide6.QtGui import QImage

    from core.scene_animation import SceneAnimation
    from views.main_window import MainWindow
    from views.video_export import PNG, export_video
    win = MainWindow()
    vp = win.viewport
    try:
        vp.scene.saved_views = [_view("A", _sh(8)), _view("B", _sh(16), x=8.0)]
        vp.scene.animation = SceneAnimation(transition=1.0, pause=0.5)
        vp.scene.shadows.__dict__.update(_sh(11).__dict__)
        kept, seen = vp.scene.shadows.to_dict(), []

        def picture(width, height, **_kw):
            seen.append(vp._sun_dir_now())
            image = QImage(width, height, QImage.Format_RGBA8888)
            image.fill(0)
            return image
        monkeypatch.setattr(vp, "render_image", picture)
        export_video(win, tmp_path / "video.png", 32, 32, 24, fmt=PNG)
        assert vp.sun_moment is None
        assert vp.scene.shadows.to_dict() == kept
        assert seen[0] == pytest.approx(_own(Scene(), _sh(8)))
        assert seen[-1] == pytest.approx(_own(Scene(), _sh(16)))
        # Halfway through the glide it is noon, and no frame jumps.
        assert seen[24] == pytest.approx(_own(Scene(), _sh(12)), abs=1e-6)
        assert max(_degrees(a, b) for a, b in zip(seen, seen[1:])) < 8.0
    finally:
        win._saved_version = vp.scene.version
        win.close()
