"""用隔离的 stdio 子进程验证菜单栏刷新、通知和重连。"""

import pathlib
import subprocess
import sys
import tempfile
import unittest


MACOS = pathlib.Path(__file__).resolve().parent.parent / "macos"

# 先收齐整批请求再乱序返回，确保响应与通知由同一个读取循环分发。
SERVER = r'''#!/usr/bin/env python3
import json
import os
import pathlib
import sys
import time

assert sys.argv[1:] == ["app-server"]
scenario = os.environ["SCENARIO"]
starts = pathlib.Path(os.environ["CODEX_HOME"]) / "starts"
first = not starts.exists()
with starts.open("a") as log:
    log.write("start\n")


def send(message):
    """每条消息以换行符结束，与 app-server 的 stdio 协议一致。"""
    print(json.dumps(message), flush=True)


init = json.loads(input())
assert init["method"] == "initialize"
send({"id": init["id"], "result": {"userAgent": "fixture"}})
assert json.loads(input())["method"] == "initialized"
seen = {init["id"]}
pending = {}
batch = 0
for line in sys.stdin:
    request = json.loads(line)
    method, key = request["method"], request["id"]
    assert isinstance(key, int) and key not in seen and method not in pending
    seen.add(key)
    pending[method] = key
    if len(pending) < 3:
        continue
    batch += 1
    account = pending.pop("account/read")
    limits = pending.pop("account/rateLimits/read")
    usage = pending.pop("account/usage/read")
    if first and scenario == "exit":
        sys.exit(2)
    if first and scenario == "hang":
        time.sleep(30)
        sys.exit(3)

    if batch == 4:
        # 已超时的旧账号结果刻意先于新结果到达。
        send({"id": late, "result": {"account": {"planType": "free"}}})
    send({"id": usage, "result": {}})
    if batch == 1:
        notice = {"method": "account/rateLimits/updated", "params": {"rateLimits": {
            "limitId": "codex", "primary": {"usedPercent": 30, "windowDurationMins": 300}
        }}}
        packet = json.dumps(notice)
        print(packet[:9], end="", flush=True)
        time.sleep(0.02)
        print(packet[9:], flush=True)
    send({"id": limits, "result": {"rateLimits": {"limitId": "codex", "primary": {
        "windowDurationMins": 10080, "usedPercent": batch * 10, "resetsAt": 1800000000
    }}}})
    if batch == 4:
        # 额度响应到达后，较新的实时值不能被尚未完成的整批刷新覆盖。
        send({"method": "account/rateLimits/updated", "params": {"rateLimits": {
            "limitId": "codex", "primary": {"windowDurationMins": 10080, "usedPercent": 44}
        }}})
    if batch == 2:
        send({"id": account, "error": {"code": -32603, "message": "workspace routing discovery timed out"}})
    elif batch == 3:
        late = account
    else:
        send({"id": account, "result": {"account": {"planType": "pro", "subscriptionExpiresAt": 1800000000}}})
'''


HARNESS = r'''
#define main QuotaMenuMain
#import "CodexQuotaMenu.m"
#undef main

/** 缩短测试等待时间，所有通信逻辑仍使用正式实现。 */
@interface SessionFixture : CodexQuotaObserver
@end
@implementation SessionFixture
/** 保留模拟进程启动和首次初始化所需的时间。 */
- (NSTimeInterval)requestTimeout { return 2; }
/** 让异常重连及主动停止都能在测试期间得到验证。 */
- (NSTimeInterval)reconnectDelay { return 0.1; }
@end

/** 等待异步回调，同时允许主线程继续处理刷新结果和额度通知。 */
static void WaitFor(BOOL (^finished)(void)) {
    NSDate *deadline = [NSDate dateWithTimeIntervalSinceNow:5];
    while (!finished() && deadline.timeIntervalSinceNow > 0) {
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.01]];
    }
    assert(finished());
}

/** 核对每轮刷新仅完成一次，且没有沿用上一轮的套餐和剩余额度。 */
static void Refresh(CodexQuotaObserver *observer, NSNumber *remaining) {
    __block BOOL done = NO;
    [observer refreshWithCompletion:^(NSDictionary *snapshot, NSError *error) {
        assert(NSThread.isMainThread && !done);
        if (remaining) {
            if (error) fprintf(stderr, "%s\n", error.localizedDescription.UTF8String);
            assert(!error && [snapshot[@"remaining"] isEqual:remaining]);
            assert([snapshot[@"weeklyWindow"][@"remaining"] isEqual:remaining]);
            assert([snapshot[@"plan"] isEqual:@"pro"]);
        } else {
            assert(error && !snapshot);
        }
        done = YES;
    }];
    WaitFor(^BOOL{ return done; });
}

/** 模拟菜单栏刷新和意外退出后的自动补查，不启动应用及真实账号服务。 */
int main(void) {
    @autoreleasepool {
        NSDictionary *env = NSProcessInfo.processInfo.environment;
        assert([QuotaFindCodexPath() isEqual:env[@"CODEX_QUOTA_CODEX_PATH"]]);
        CodexQuotaObserver *observer = [[SessionFixture alloc] initWithTracker:[QuotaDailyUsageTracker new]];
        __block BOOL notified = NO;
        __block int reconnects = 0;
        observer.onUpdate = ^(NSDictionary *update) {
            if ([update[@"fiveHourWindow"][@"remaining"] isEqual:@70]) notified = YES;
        };
        observer.onReconnect = ^{ reconnects++; };
        BOOL reuse = [env[@"SCENARIO"] isEqual:@"reuse"];
        if (reuse) {
            Refresh(observer, @90);
            Refresh(observer, nil);
            Refresh(observer, nil);
            Refresh(observer, @56);
        } else {
            Refresh(observer, nil);
            WaitFor(^BOOL{ return reconnects == 1; });
            Refresh(observer, @90);
        }
        WaitFor(^BOOL{ return notified; });
        [observer stop];
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.3]];
        assert(reconnects == (reuse ? 0 : 1));
    }
    return 0;
}
'''


class MenuSessionTests(unittest.TestCase):
    """在临时目录中运行原生客户端和模拟服务，禁止回退到本机 CLI。"""

    @classmethod
    def setUpClass(cls):
        """为所有场景编译一次原生测试程序。"""
        workspace = tempfile.TemporaryDirectory()
        cls.addClassCleanup(workspace.cleanup)
        cls.binary = pathlib.Path(workspace.name) / "session-test"
        subprocess.run(
            [
                "xcrun", "clang", "-fobjc-arc", "-framework", "Cocoa",
                "-framework", "UserNotifications", "-I", str(MACOS),
                "-x", "objective-c", "-", "-o", str(cls.binary),
            ],
            input=HARNESS, text=True, check=True,
        )

    def run_scenario(self, scenario, starts):
        """每个场景独立统计启动次数，子进程只接收隔离环境。"""
        with tempfile.TemporaryDirectory() as home:
            server = pathlib.Path(home) / "codex"
            server.write_text(SERVER, encoding="utf-8")
            server.chmod(0o700)
            result = subprocess.run(
                [str(self.binary)], cwd=home, capture_output=True, text=True, timeout=20,
                env={"HOME": home, "CODEX_HOME": home, "CODEX_QUOTA_CODEX_PATH": str(server),
                     "SCENARIO": scenario, "PATH": str(pathlib.Path(sys.executable).parent)},
            )
            self.assertEqual((server.parent / "starts").read_text().splitlines(), ["start"] * starts)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_reuse_after_rpc_error_and_late_response(self):
        """接口错误和单个响应超时后复用同一进程。"""
        self.run_scenario("reuse", 1)

    def test_reconnect_after_exit(self):
        """进程意外退出后只重连一次。"""
        self.run_scenario("exit", 2)

    def test_reconnect_after_unresponsive_process(self):
        """完全无响应的进程必须被回收并重新启动。"""
        self.run_scenario("hang", 2)
