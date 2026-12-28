"""Exercise the production barge path and shared directional entry point."""
import subprocess
import tempfile
from pathlib import Path

root = Path("upstream")


def function(file, signature):
    source = (root / file).read_text()
    return signature + source.split(signature, 1)[1].split("\n}\n", 1)[0] + "\n}\n"


barge = function("objs/barge.cc", "void Barge_object::travel_to_tile(")
steering = function("gamewin.cc", "void Game_window::start_actor_step(")
input_code = (root / "exult.cc").read_text()
assert "gwin->start_actor_step(joy_aim_x, joy_aim_y, speed)" in input_code
assert "joy_aim_x                = aim_dx;" in input_code
assert "joy_aim_y                = aim_dy;" in input_code
virtual_pad = (root / "ios/GamePadView.m").read_text()
for axis in ("LEFTX", "LEFTY"):
    assert f"SDL_GAMEPAD_AXIS_{axis}" in virtual_pad

fixture = r"""
#include <cassert>
#include <initializer_list>
#include "tiles.h"

struct Zombie {
    int calls = 0;
    Tile_coord from, to;
    bool NewPath(Tile_coord src, Tile_coord dest, void*) {
        ++calls;
        from = src;
        to = dest;
        return true;
    }
};
struct Queue {
    int calls = 0;
    void add(int, void*) { ++calls; }
};
struct Game {
    static int get_ticks() { return 0; }
};
int Get_direction4(int, int) { return 0; }

struct Barge_object {
    Zombie *path = nullptr;
    Queue queue;
    Barge_object *gwin = this;
    Tile_coord hot, center, after_hot, after_center;
    int frame_time = 0;
    bool ice_raft = false;
    bool in_queue() { return queue.calls > 0; }
    Queue* get_tqueue() { return &queue; }
    Tile_coord get_tile() { return hot; }
    Tile_coord get_center() { return center; }
    void face_direction(int) { hot = after_hot; center = after_center; }
    void travel_to_tile(const Tile_coord&, int);
    ~Barge_object() { delete path; }
};
struct Actor {
    int get_lift() { return 2; }
};
struct Game_window {
    Actor actor;
    Actor *main_actor = &actor;
    Barge_object *moving_barge = nullptr;
    Tile_coord aim;
    int get_width() { return 320; }
    int get_height() { return 200; }
    int get_scrolltx() { return c_num_tiles - 5; }
    int get_scrollty() { return 20; }
    void start_actor_step(int, int, int);
    void start_actor(int x, int y, int speed) { aim = Tile_coord(x, y, speed); }
};

BAR_GE
STEER_ING

int main() {
    Barge_object boat;
    boat.hot = Tile_coord(c_num_tiles - 1, 41, 1);
    boat.center = Tile_coord(0, 40, 1);
    boat.after_hot = Tile_coord(1, 39, 1);
    boat.after_center = Tile_coord(1, 40, 1);
    boat.travel_to_tile(Tile_coord(c_num_tiles - 1, 35, 1), 125);
    assert(boat.path->calls == 2 && boat.queue.calls == 1);
    assert(boat.path->from.tx == 1 && boat.path->from.ty == 39);
    assert(boat.path->to.tx == 0 && boat.path->to.ty == 33 && boat.path->to.tz == 1);

    Barge_object raft;
    raft.ice_raft = true;
    raft.hot = Tile_coord(10, 11, 0);
    raft.travel_to_tile(Tile_coord(15, 11, 0), 125);
    assert(raft.path->calls == 1 && raft.path->from.tx == 10 && raft.path->to.tx == 15);

    Game_window window;
    window.start_actor_step(50, 0, 125);
    assert(window.aim.tx == 210 && window.aim.ty == 100);
    window.moving_barge = &boat;
    for (int offset : {-50, 50}) {
        window.start_actor_step(offset, 0, 80);
        assert(window.aim.tx == 6 * c_tilesize + c_tilesize / 2 - 8 + offset);
        assert(window.get_scrollty() + (window.aim.ty + 8) / c_tilesize == boat.center.ty);
        assert(window.aim.tz == 80);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "steering.cc"
    binary = Path(tmp) / "steering"
    source.write_text(fixture.replace("BAR_GE", barge).replace("STEER_ING", steering))
    subprocess.run(
        ["c++", "-std=c++17", "-I", str(root), "-I", str(root / "headers"),
         str(source), "-o", str(binary)], check=True,
    )
    subprocess.run([str(binary)], check=True)

print("PASS: ship turning and world wrap, ice raft, east/west heading and land movement")
