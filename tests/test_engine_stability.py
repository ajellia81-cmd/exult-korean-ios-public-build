"""Run the production MIDI factory/init path and sleep decisions with fake inputs."""
import subprocess
import tempfile
from pathlib import Path

root = Path("upstream")


def extract(file, signature):
    source = (root / file).read_text()
    return signature + source.split(signature, 1)[1].split("\n}\n", 1)[0] + "\n}\n"


midi = extract("audio/midi_drivers/LowLevelMidiDriver.cpp", "int LowLevelMidiDriver::initThreadedSynth()")
factory = extract("audio/midi_drivers/MidiDriver.cpp", "std::shared_ptr<MidiDriver> MidiDriver::createInstance(")
sleep = extract("schedule.cc", "void Sleep_schedule::now_what()")
no_bed = sleep[sleep.index("\tif (!bed_obj && npc == gwin->get_main_actor())"):].split("\n\tconst int frnum", 1)[0]
walk = sleep[sleep.index("\t\t// Get within 3 tiles."):].split("\n\t\tbreak;", 1)[0]
fixture = r"""
#include <cassert>
#include <chrono>
#include <iostream>
#include <memory>
#include <mutex>
#include <queue>
#include <string>
#include <strings.h>
#include <thread>
#include <vector>
using sint32 = int;
using uint32 = unsigned;
enum { LLMD_MSG_NONE, LLMD_MSG_THREAD_INIT, LLMD_MSG_THREAD_INIT_FAILED };
struct ComMessage {
    int type;
    struct { struct { int code; } init_failed; } data;
    ComMessage(int type, int code): type(type), data{{code}} {}
};
struct MidiDriver : std::enable_shared_from_this<MidiDriver> {
    virtual ~MidiDriver() = default;
    virtual int initMidiDriver(uint32, bool) = 0;
    static std::shared_ptr<MidiDriver> createInstance(const std::string&, uint32, bool);
};
struct LowLevelMidiDriver : MidiDriver {
    std::unique_ptr<std::thread> thread;
    bool quit_thread = false, fail;
    std::mutex mutex;
    std::queue<ComMessage> messages;
    explicit LowLevelMidiDriver(bool fail): fail(fail) {}
    ~LowLevelMidiDriver() { if (thread) thread->join(); }
    void giveinfo() {}
    void destroyThreadedSynth() { std::abort(); }
    auto LockMutex() { return std::unique_lock<std::mutex>(mutex); }
    void sendComMessage(ComMessage message) { auto lock = LockMutex(); messages.push(message); }
    int peekComMessageType(std::chrono::milliseconds) {
        auto lock = LockMutex();
        return messages.empty() ? LLMD_MSG_NONE : messages.front().type;
    }
    static void threadMain_Static(std::shared_ptr<LowLevelMidiDriver> self) {
        auto lock = self->LockMutex();
        self->messages.pop();
        if (self->fail) self->messages.emplace(LLMD_MSG_THREAD_INIT_FAILED, -1);
    }
    static void yield() { std::this_thread::yield(); }
    int initThreadedSynth();
    int initMidiDriver(uint32, bool) override {
        int result = initThreadedSynth();
        if (fail) assert(result == -1 && !thread && messages.empty());
        return result;
    }
};
struct DriverDesc {
    const char* name;
    bool fail;
    std::shared_ptr<MidiDriver> createInstance() const {
        return std::make_shared<LowLevelMidiDriver>(fail);
    }
};
const DriverDesc core{"CoreMidi", true}, fallback{"Fallback", false};
const std::vector<const DriverDesc*> midi_drivers{&core, &fallback};
void InitMidiDriverVector() {}
namespace Pentagram { using ::strcasecmp; }
auto& pout = std::cout;
MIDI_INIT
MIDI_FACTORY

struct Actor_action {};
struct Schedule { enum { follow_avatar = 1 }; };
struct Actor {
    int delay = 0, pace = 0, schedule = 0;
    Actor_action* action = nullptr;
    void start_std() { delay = 100; }
    void start(int p, int d = 0) { pace = p; delay = d; }
    void set_schedule_type(int value) { schedule = value; }
    void set_action(Actor_action* value) { action = value; }
    int get_tile() { return 0; }
};
struct Game { Actor* main; Actor* get_main_actor() { return main; } };
struct Actor_pathfinder_client { Actor_pathfinder_client(Actor*, int) {} };
struct Path_walking_actor_action {
    static Actor_action* create_path(int, Actor_action* path, const Actor_pathfinder_client&) { return path; }
};
void missing_bed(Actor* npc, Game* gwin, bool for_nap_time) {
    const bool bed_obj = false;
    MISSING_BED
}
void walk_to_bed(Actor* npc, Actor_action* bloc, bool for_nap_time) {
    WALK_TO_BED
}

int main() {
    auto driver = std::dynamic_pointer_cast<LowLevelMidiDriver>(MidiDriver::createInstance("CoreMidi",48000,true));
    assert(driver && !driver->fail);
    auto working = MidiDriver::createInstance("Fallback",48000,true);
    assert(working);

    Actor npc;
    Game game{&npc};
    missing_bed(&npc,&game,true);
    assert(npc.schedule == Schedule::follow_avatar);
    npc = {};
    missing_bed(&npc,&game,false);
    assert(npc.delay > 0 && !npc.schedule);
    npc = {};
    walk_to_bed(&npc,nullptr,true);
    assert(npc.schedule == Schedule::follow_avatar && !npc.pace);
    npc = {};
    walk_to_bed(&npc,nullptr,false);
    assert(npc.pace == 200 && npc.delay == 200);
    Actor_action path;
    npc = {};
    walk_to_bed(&npc,&path,true);
    assert(npc.action == &path && npc.pace == 200 && !npc.schedule);
}
"""

fixture = (fixture.replace("MIDI_INIT", midi).replace("MIDI_FACTORY", factory)
           .replace("MISSING_BED", no_bed).replace("WALK_TO_BED", walk))
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "engine.cc"
    binary = Path(tmp) / "engine"
    source.write_text(fixture)
    subprocess.run(["c++", "-std=c++17", "-pthread", str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], timeout=10, check=True)

print("PASS: MIDI initialization failure and fallback, unavailable bed, delayed retry, and normal path")
