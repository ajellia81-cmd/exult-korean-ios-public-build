"""Exercise the UIKit callbacks from the production source with synthetic touches."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

source = Path("upstream/ios/GamePadView.m").read_text()


def method(class_name, selector):
    implementation = source.split(f"@implementation {class_name}\n", 1)[1].split("\n@end", 1)[0]
    callbacks = re.findall(
        rf"^- \(void\){selector}(?::[^\n]+)? \{{\n.*?^\}}",
        implementation, re.M | re.S,
    )
    assert len(callbacks) == 1, (class_name, selector)
    return callbacks[0]


stick_end = method("DPadView", "touchesEnded")
stick_cancel = method("DPadView", "touchesCancelled")
stick_reset = method("DPadView", "reset")
button_cancel = method("GamePadButton", "touchesCancelled")
button_press = method("GamePadButton", "setPressed")
assert "[self touchesEnded:touches withEvent:event]" in stick_cancel
assert "containsObject:current_input_source" in stick_end
assert "[self reset]" in stick_end
assert "self.pressed = NO;" in button_cancel
assert "[self.delegate buttonUp:self]" in button_press

if sys.platform != "darwin":
    print("PASS: cancellation routes to the existing stick and button release paths")
    sys.exit(0)

fixture = r"""
#import <Foundation/Foundation.h>
typedef NSObject UITouch;
typedef NSObject UIEvent;
typedef struct { double x, y; } CGPoint;
static CGPoint CGPointMake(double x, double y) { return (CGPoint){x, y}; }

enum { SDL_GAMEPAD_AXIS_LEFTX, SDL_GAMEPAD_AXIS_LEFTY };
static int virtual_pad[2] = {33, 44};
static int physical_pad[2] = {55, 66};
static int *SDL_GetGamepadJoystick(int *pad) { return pad; }
static void SDL_SetJoystickVirtualAxis(int *pad, int axis, int value) { pad[axis] = value; }

@interface DPadView : NSObject
@property BOOL vjoyIsActive;
@property (strong) UITouch *vjoyInputSource;
@property int *vjoyGamepad;
@property CGPoint vjoyCenter, vjoyCurrent;
- (void)touchesCancelled:(NSSet *)touches withEvent:(UIEvent *)event;
@end
@implementation DPadView
- (void)updateViewTransform {}
STICK_METHODS
@end

@interface ButtonDelegate : NSObject
@property int downs, ups;
- (void)buttonDown:(id)button;
- (void)buttonUp:(id)button;
@end
@implementation ButtonDelegate
- (void)buttonDown:(id)button { self.downs++; }
- (void)buttonUp:(id)button { self.ups++; }
@end

@interface GamePadButton : NSObject
@property BOOL pressed;
@property (strong) ButtonDelegate *delegate;
- (void)touchesCancelled:(NSSet *)touches withEvent:(UIEvent *)event;
@end
@implementation GamePadButton
@synthesize pressed;
- (void)setNeedsDisplay {}
BUTTON_METHODS
@end

int main(void) {
    @autoreleasepool {
        UITouch *owner = [UITouch new], *other = [UITouch new];
        DPadView *stick = [DPadView new];
        stick.vjoyGamepad = virtual_pad;
        stick.vjoyIsActive = YES;
        stick.vjoyInputSource = owner;
        [stick touchesCancelled:[NSSet setWithObject:other] withEvent:nil];
        assert(stick.vjoyIsActive && virtual_pad[0] == 33 && virtual_pad[1] == 44);
        [stick touchesCancelled:[NSSet setWithObjects:owner, other, nil] withEvent:nil];
        assert(!stick.vjoyIsActive && !stick.vjoyInputSource);
        assert(!virtual_pad[0] && !virtual_pad[1]);
        assert(physical_pad[0] == 55 && physical_pad[1] == 66);

        GamePadButton *a = [GamePadButton new], *b = [GamePadButton new];
        a.delegate = [ButtonDelegate new];
        b.delegate = [ButtonDelegate new];
        a.pressed = b.pressed = YES;
        [a touchesCancelled:[NSSet setWithObject:owner] withEvent:nil];
        [a touchesCancelled:[NSSet setWithObject:owner] withEvent:nil];
        assert(!a.pressed && a.delegate.downs == 1 && a.delegate.ups == 1);
        assert(b.pressed && b.delegate.ups == 0);
    }
}
"""
fixture = fixture.replace("STICK_METHODS", "\n".join([stick_reset, stick_end, stick_cancel]))
fixture = fixture.replace("BUTTON_METHODS", "\n".join([button_press, button_cancel]))
with tempfile.TemporaryDirectory() as tmp:
    program = Path(tmp) / "cancel.m"
    exe = Path(tmp) / "cancel"
    program.write_text(fixture)
    subprocess.run(
        ["xcrun", "--sdk", "macosx", "clang", "-fobjc-arc", "-framework", "Foundation",
         str(program), "-o", str(exe)], check=True,
    )
    subprocess.run([str(exe)], check=True)

print("PASS: touch cancellation, other finger, virtual axes, physical pad isolation and button release")
