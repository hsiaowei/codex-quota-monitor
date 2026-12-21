#!/usr/bin/env python3
import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import patch


MODULE_PATH = pathlib.Path(__file__).with_name("codex_quota.py")
CODEX_USE_PATH = pathlib.Path(__file__).with_name("codex-use.sh")
MACOS_SOURCE_PATH = pathlib.Path(__file__).parent.parent / "macos" / "CodexQuotaMenu.m"
JWT_SUBSCRIPTION_HEADER_PATH = pathlib.Path(__file__).parent.parent / "macos" / "JWTSubscription.h"
SPEC = importlib.util.spec_from_file_location("codex_quota", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)



FIXTURE = {
    "account": {
        "account": {
            "type": "chatgpt",
            "email": "example.user@example.com",
            "planType": "plus",
        },
        "requiresOpenaiAuth": True,
    },
    "limits": {
        "rateLimits": {
            "limitId": "codex",
            "primary": {
                "usedPercent": 94,
                "windowDurationMins": 10080,
                "resetsAt": 1786324692,
            },
            "planType": "plus",
            "credits": {"hasCredits": False, "unlimited": False, "balance": "0"},
        },
        "rateLimitsByLimitId": {
            "codex": {
                "limitId": "codex",
                "primary": {
                    "usedPercent": 94,
                    "windowDurationMins": 10080,
                    "resetsAt": 1786324692,
                },
                "planType": "plus",
            }
        },
        "rateLimitResetCredits": {"availableCount": 1, "credits": []},
    },
    "usage": {
        "summary": {"lifetimeTokens": 1234567},
        "dailyUsageBuckets": [
            {"startDate": "2026-08-09", "tokens": 1200},
            {"startDate": "2026-08-10", "tokens": 45678},
        ],
    },
    "todayWeeklyQuota": {
        "usedPercent": 5,
        "trackingStartedAt": 1786147200,
        "lastObservedAt": 1786147200,
        "isEstimate": True,
    },
    "fetchedAt": 1786147200,
}


class QuotaTests(unittest.TestCase):
    def test_find_codex_uses_bundled_cli_when_path_and_legacy_links_are_missing(self):
        with tempfile.TemporaryDirectory() as directory:
            bundled = pathlib.Path(directory) / "codex"
            bundled.write_text("#!/bin/sh\n", encoding="utf-8")
            bundled.chmod(0o755)
            with (
                patch.dict(MODULE.os.environ, {}, clear=True),
                patch.object(MODULE.shutil, "which", return_value=None),
                patch.object(MODULE, "CODEX_CLI_CANDIDATES", (str(bundled),)),
            ):
                self.assertEqual(MODULE.find_codex(), str(bundled))

    def test_find_codex_prefers_explicit_override(self):
        with tempfile.TemporaryDirectory() as directory:
            configured = pathlib.Path(directory) / "custom-codex"
            configured.write_text("#!/bin/sh\n", encoding="utf-8")
            configured.chmod(0o755)
            with (
                patch.dict(
                    MODULE.os.environ,
                    {"CODEX_QUOTA_CODEX_PATH": str(configured)},
                    clear=True,
                ),
                patch.object(MODULE.shutil, "which", return_value=None),
            ):
                self.assertEqual(MODULE.find_codex(), str(configured))

    def test_codex_use_version_reports_plugin_and_app_versions(self):
        result = subprocess.run(
            ["/bin/sh", str(CODEX_USE_PATH), "version"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("codex-quota-monitor v0.9.1", result.stdout)
        self.assertIn("CodexQuotaMenu v0.9.1 (build 23)", result.stdout)

    def test_codex_use_help_lists_version_command(self):
        result = subprocess.run(
            ["/bin/sh", str(CODEX_USE_PATH), "--help"],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("version", result.stdout)
        self.assertNotIn("subscription", result.stdout)

    def test_menu_bar_compacts_five_hour_and_weekly_remaining_percentages(self):
        source = MACOS_SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn('@"5h %.0f%% · 周 %.0f%%"', source)
        self.assertIn("applyObservationToStatusItem", source)
        self.assertIn('_latestSnapshot = snapshot;', source)

    def test_menu_bar_collapses_only_missing_pro_five_hour_window(self):
        """用模拟额度检查折叠和恢复，避免启动真实的额度查询。"""
        source = r'''
#define main QuotaMenuMain
#import "CodexQuotaMenu.m"
#undef main

/** 只构造弹窗视图，覆盖连续刷新、实时补回窗口和切换套餐。 */
int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        QuotaViewController *controller = [QuotaViewController new];
        NSView *view = controller.view;
        NSTextField *title = [controller valueForKey:@"fiveHourWindowLabel"];
        NSTextField *percent = [controller valueForKey:@"fiveHourPercentLabel"];
        NSTextField *account = [controller valueForKey:@"accountLabel"];
        NSTextField *state = [controller valueForKey:@"stateLabel"];
        NSTextField *weeklyPercent = [controller valueForKey:@"percentLabel"];
        NSView *weekly = [controller valueForKey:@"windowLabel"];
        NSView *card = [controller valueForKey:@"subscriptionCard"];
        NSRect weeklyFrame = weekly.frame, cardFrame = card.frame;
        CGFloat fullHeight = NSHeight(view.frame);
        NSError *timeout = QuotaError(@"workspace routing discovery timed out");
        [controller showError:timeout];
        assert([state.stringValue isEqualToString:@"读取失败"]);
        NSMutableDictionary *snapshot = [@{@"mainWindowDuration": @10080, @"account": @"Test",
            @"fetchedAt": NSDate.date, @"resetsAt": @1800000000} mutableCopy];
        for (NSString *plan in @[@"pro", @"Pro Lite", @"pro_lite", @"PRO-LITE"]) {
            snapshot[@"plan"] = plan;
            [controller showSnapshot:snapshot];
            [controller updateQuotaObservation:@{@"weeklyWindow": @{@"used": @20, @"remaining": @80}}];
            assert(title.hidden && percent.hidden);
            assert(NSHeight(view.frame) == fullHeight - 124);
            assert(controller.preferredContentSize.height == NSHeight(view.frame));
            assert(NSMinY(weekly.frame) == NSMinY(weeklyFrame) - 124);
            assert(NSEqualRects(card.frame, cardFrame));
        }
        NSString *lastAccount = account.stringValue;
        [controller setLoading];
        [controller showError:timeout];
        assert([account.stringValue isEqual:lastAccount] && [weeklyPercent.stringValue isEqual:@"80%"]);
        assert([state.stringValue isEqual:@"上次数据"] && [state.toolTip isEqual:timeout.localizedDescription]);
        assert(title.hidden && NSHeight(view.frame) == fullHeight - 124);
        [controller updateQuotaObservation:@{@"fiveHourWindow":
            @{@"remaining": @80, @"used": @20, @"resetsAt": @1800000000}}];
        assert(!title.hidden && [percent.stringValue isEqualToString:@"80%"]);
        assert([state.stringValue isEqual:@"上次数据"]);
        assert(NSHeight(view.frame) == fullHeight && NSEqualRects(weekly.frame, weeklyFrame));
        snapshot[@"plan"] = @"pro";
        snapshot[@"fiveHourWindow"] = @{@"remaining": @0, @"used": @100, @"resetsAt": @1800000000};
        [controller showSnapshot:snapshot];
        assert([state.stringValue isEqual:@"实时"] && !state.toolTip);
        assert(!title.hidden && [percent.stringValue isEqualToString:@"0%"]);
        [snapshot removeObjectForKey:@"fiveHourWindow"];
        [controller showSnapshot:snapshot];
        snapshot[@"plan"] = @"plus";
        [controller showSnapshot:snapshot];
        assert(!title.hidden && [percent.stringValue isEqualToString:@"暂无数据"]);
        assert(NSHeight(view.frame) == fullHeight && NSEqualRects(weekly.frame, weeklyFrame));
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            binary = pathlib.Path(directory) / "five-hour-layout-test"
            result = subprocess.run(
                [
                    "xcrun", "clang", "-fobjc-arc", "-framework", "Cocoa",
                    "-framework", "UserNotifications", "-I", str(MACOS_SOURCE_PATH.parent),
                    "-x", "objective-c", "-", "-o", str(binary),
                ],
                input=source, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_subscription_card_does_not_reuse_reset_credit_expiration(self):
        source = MACOS_SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn('@"订阅有效期 暂无数据"', source)
        self.assertIn('@"subscriptionExpiresAt"', source)
        self.assertIn('@"auth.json"', source)
        self.assertIn('CQMSubscriptionExpirationFromAuthFile', source)
        self.assertIn('@"subscriptionRenewalPlan"', source)
        self.assertIn('NSString *liveQuotaPlan = accountPlan ?: bucketPlan;', source)
        self.assertIn('account[@"planType"]', source)
        self.assertIn('codexBucket[@"planType"]', source)
        self.assertIn('@"source": @"jwt"', source)
        self.assertNotIn('CODEX_QUOTA_SUBSCRIPTION_EXPIRY_DAY', source)
        self.assertNotIn('subscriptionExpiryDay', source)
        self.assertIn('subscriptionFormatter.dateFormat = @"yyyy-MM-dd HH:mm";', source)
        self.assertNotIn('resetInfo[@"expiresAt"]', source)

    def test_expired_subscription_is_renewed_only_for_live_plus_or_pro_plan(self):
        source = r'''
#import <Foundation/Foundation.h>
#import "JWTSubscription.h"

static NSDate *Date(NSString *value) {
    NSISO8601DateFormatter *formatter = [[NSISO8601DateFormatter alloc] init];
    return [formatter dateFromString:value];
}

static NSString *Format(NSDate *value) {
    NSDateFormatter *formatter = [[NSDateFormatter alloc] init];
    formatter.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
    formatter.calendar = [[NSCalendar alloc] initWithCalendarIdentifier:NSCalendarIdentifierGregorian];
    formatter.timeZone = [NSTimeZone timeZoneWithName:@"Asia/Shanghai"];
    formatter.dateFormat = @"yyyy-MM-dd HH:mm";
    return [formatter stringFromDate:value];
}

int main(void) {
    @autoreleasepool {
        setenv("TZ", "Asia/Shanghai", 1);
        [NSTimeZone resetSystemTimeZone];
        NSDate *claimed = Date(@"2026-10-27T01:17:32Z");
        NSDate *after = Date(@"2026-10-27T01:18:00Z");
        BOOL inferred = NO;
        NSDate *plus = CQMEffectiveSubscriptionExpiration(claimed, after, @"plus", &inferred);
        printf("%s|%s|%ld\n", Format(plus).UTF8String, inferred ? "yes" : "no",
               (long)CQMSubscriptionRemainingDays(plus, after));

        inferred = YES;
        NSDate *freePlan = CQMEffectiveSubscriptionExpiration(claimed, after, @"free", &inferred);
        printf("%s|%s|%ld\n", Format(freePlan).UTF8String, inferred ? "yes" : "no",
               (long)CQMSubscriptionRemainingDays(freePlan, after));

        NSDate *before = Date(@"2026-10-27T01:16:00Z");
        inferred = YES;
        NSDate *future = CQMEffectiveSubscriptionExpiration(claimed, before, @"pro", &inferred);
        printf("%s|%s|%ld\n", Format(future).UTF8String, inferred ? "yes" : "no",
               (long)CQMSubscriptionRemainingDays(future, before));

        NSDate *monthEnd = Date(@"2027-01-31T01:00:00Z");
        NSDate *afterFebruary = Date(@"2027-03-01T00:00:00Z");
        inferred = NO;
        NSDate *anchored = CQMEffectiveSubscriptionExpiration(monthEnd, afterFebruary, @"plus", &inferred);
        printf("%s|%s\n", Format(anchored).UTF8String, inferred ? "yes" : "no");
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            binary = pathlib.Path(directory) / "subscription-renewal-test"
            compile_result = subprocess.run(
                [
                    "xcrun",
                    "clang",
                    "-fobjc-arc",
                    "-framework",
                    "Foundation",
                    "-I",
                    str(JWT_SUBSCRIPTION_HEADER_PATH.parent),
                    "-x",
                    "objective-c",
                    "-",
                    "-o",
                    str(binary),
                ],
                input=source,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "2026-11-27 09:17|yes|31",
                "2026-10-27 09:17|no|0",
                "2026-10-27 09:17|no|1",
                "2027-03-31 09:00|yes",
            ],
        )

    def test_subscription_expiration_reads_only_dedicated_jwt_claim(self):
        source = r'''
#import <Foundation/Foundation.h>
#import "JWTSubscription.h"

static NSString *Base64URL(NSData *data) {
    NSMutableString *encoded = [[data base64EncodedStringWithOptions:0] mutableCopy];
    [encoded replaceOccurrencesOfString:@"+" withString:@"-" options:0 range:NSMakeRange(0, encoded.length)];
    [encoded replaceOccurrencesOfString:@"/" withString:@"_" options:0 range:NSMakeRange(0, encoded.length)];
    while ([encoded hasSuffix:@"="]) [encoded deleteCharactersInRange:NSMakeRange(encoded.length - 1, 1)];
    return encoded;
}

static NSString *Format(NSDate *value) {
    if (!value) return @"nil";
    NSDateFormatter *formatter = [[NSDateFormatter alloc] init];
    formatter.locale = [NSLocale localeWithLocaleIdentifier:@"en_US_POSIX"];
    formatter.calendar = [[NSCalendar alloc] initWithCalendarIdentifier:NSCalendarIdentifierGregorian];
    formatter.timeZone = [NSTimeZone timeZoneWithName:@"Asia/Shanghai"];
    formatter.dateFormat = @"yyyy-MM-dd HH:mm";
    return [formatter stringFromDate:value];
}

int main(void) {
    @autoreleasepool {
        setenv("TZ", "Asia/Shanghai", 1);
        [NSTimeZone resetSystemTimeZone];
        NSDictionary *payload = @{
            @"exp": @4102444800,
            @"https://api.openai.com/auth": @{
                @"chatgpt_subscription_active_until": @"2026-10-27T01:17:32+00:00"
            }
        };
        NSData *payloadData = [NSJSONSerialization dataWithJSONObject:payload options:0 error:nil];
        NSString *token = [NSString stringWithFormat:@"e30.%@.signature", Base64URL(payloadData)];
        NSDate *expiration = CQMSubscriptionExpirationFromIDToken(token);

        NSString *authPath = [NSTemporaryDirectory() stringByAppendingPathComponent:
            [NSString stringWithFormat:@"jwt-subscription-%@.json", NSUUID.UUID.UUIDString]];
        NSDictionary *auth = @{ @"tokens": @{ @"id_token": token } };
        [[NSJSONSerialization dataWithJSONObject:auth options:0 error:nil] writeToFile:authPath atomically:YES];
        NSDate *fromFile = CQMSubscriptionExpirationFromAuthFile(authPath);
        [NSFileManager.defaultManager removeItemAtPath:authPath error:nil];

        NSDictionary *expOnlyPayload = @{ @"exp": @4102444800 };
        NSData *expOnlyData = [NSJSONSerialization dataWithJSONObject:expOnlyPayload options:0 error:nil];
        NSString *expOnlyToken = [NSString stringWithFormat:@"e30.%@.signature", Base64URL(expOnlyData)];

        printf("%s\n", Format(expiration).UTF8String);
        printf("%s\n", Format(fromFile).UTF8String);
        printf("%s\n", Format(CQMSubscriptionExpirationFromIDToken(expOnlyToken)).UTF8String);
        printf("%s\n", Format(CQMSubscriptionExpirationFromIDToken(@"invalid")).UTF8String);
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            binary = pathlib.Path(directory) / "jwt-subscription-test"
            compile_result = subprocess.run(
                [
                    "xcrun",
                    "clang",
                    "-fobjc-arc",
                    "-framework",
                    "Foundation",
                    "-I",
                    str(JWT_SUBSCRIPTION_HEADER_PATH.parent),
                    "-x",
                    "objective-c",
                    "-",
                    "-o",
                    str(binary),
                ],
                input=source,
                capture_output=True,
                text=True,
            )
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
        self.assertEqual(
            result.stdout.splitlines(),
            ["2026-10-27 09:17", "2026-10-27 09:17", "nil", "nil"],
        )

    def test_extracts_weekly_window(self):
        windows = MODULE.extract_windows(FIXTURE["limits"])
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0].duration_minutes, 10080)
        self.assertEqual(windows[0].remaining_percent, 6)

    def test_five_hour_window_is_named_and_rendered_separately(self):
        data = deepcopy(FIXTURE)
        bucket = data["limits"]["rateLimitsByLimitId"]["codex"]
        bucket["secondary"] = {
            "usedPercent": 25,
            "windowDurationMins": 300,
            "resetsAt": 1786149000,
        }
        windows = MODULE.extract_windows(data["limits"])
        five_hour = next(window for window in windows if window.duration_minutes == 300)
        self.assertEqual(five_hour.remaining_percent, 75)
        output = MODULE.render_markdown(data)
        self.assertIn("### 5 小时额度", output)
        self.assertIn("剩余 75%", output)
        self.assertIn("已用 25%", output)

    def test_only_codex_bucket_is_used_when_reserve_bucket_has_same_windows(self):
        data = deepcopy(FIXTURE)
        data["limits"]["rateLimitsByLimitId"] = {
            "gpt-reserve": {
                "limitId": "gpt-reserve",
                "limitName": "base_model_inference",
                "primary": {
                    "usedPercent": 0,
                    "windowDurationMins": 10080,
                    "resetsAt": 1786324692,
                },
                "secondary": {
                    "usedPercent": 0,
                    "windowDurationMins": 300,
                    "resetsAt": 1786149000,
                },
            },
            "codex": {
                "limitId": "codex",
                "primary": {
                    "usedPercent": 8,
                    "windowDurationMins": 10080,
                    "resetsAt": 1786324692,
                },
                "secondary": {
                    "usedPercent": 25,
                    "windowDurationMins": 300,
                    "resetsAt": 1786149000,
                },
            },
        }
        windows = MODULE.extract_windows(data["limits"])
        self.assertEqual({window.limit_id for window in windows}, {"codex"})
        weekly = next(window for window in windows if window.duration_minutes == 10080)
        five_hour = next(window for window in windows if window.duration_minutes == 300)
        self.assertEqual(weekly.remaining_percent, 92)
        self.assertEqual(five_hour.remaining_percent, 75)
        output = MODULE.render_markdown(data)
        self.assertEqual(output.count("### 周额度"), 1)
        self.assertEqual(output.count("### 5 小时额度"), 1)
        self.assertNotIn("gpt-reserve", output)
        self.assertNotIn("base_model_inference", output)
        with tempfile.TemporaryDirectory() as temp_dir:
            tracked = MODULE.build_today_weekly_quota_usage(
                data["limits"], cache_path=pathlib.Path(temp_dir) / "daily-quota.json"
            )
            self.assertIsNotNone(tracked)
            self.assertEqual(tracked["usedPercent"], 0)

    def test_top_level_codex_rate_limits_remain_supported(self):
        limits = deepcopy(FIXTURE["limits"])
        limits["rateLimitsByLimitId"] = {
            "gpt-reserve": {
                "limitId": "gpt-reserve",
                "primary": {
                    "usedPercent": 0,
                    "windowDurationMins": 10080,
                    "resetsAt": 1786324692,
                },
            }
        }
        limits["rateLimits"].pop("limitId", None)
        windows = MODULE.extract_windows(limits)
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0].limit_id, "codex")
        self.assertEqual(windows[0].remaining_percent, 6)

    def test_markdown_uses_real_percent_and_masks_email(self):
        output = MODULE.render_markdown(FIXTURE)
        self.assertIn("周额度", output)
        self.assertIn("剩余 6%", output)
        self.assertIn("ex*****@example.com", output)
        self.assertNotIn("example.user@example.com", output)
        self.assertIn("可用额度重置券：**1 次**", output)
        self.assertIn("### 周额度（今日消耗：约5%）", output)
        self.assertNotIn("周额度消耗：", output)

    def test_daily_weekly_quota_accumulates_only_positive_changes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = pathlib.Path(temp_dir) / "daily-quota.json"
            first = datetime(2026, 8, 19, 8, tzinfo=timezone.utc)
            result = MODULE.record_daily_weekly_quota_usage(20, now=first, cache_path=cache)
            self.assertEqual(result["usedPercent"], 0)

            result = MODULE.record_daily_weekly_quota_usage(
                23, now=first.replace(hour=9), cache_path=cache
            )
            self.assertEqual(result["usedPercent"], 3)

            result = MODULE.record_daily_weekly_quota_usage(
                21, now=first.replace(hour=10), cache_path=cache
            )
            self.assertEqual(result["usedPercent"], 3)

            result = MODULE.record_daily_weekly_quota_usage(
                25, now=first.replace(hour=11), cache_path=cache
            )
            self.assertEqual(result["usedPercent"], 7)

    def test_daily_weekly_quota_resets_on_next_local_day(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = pathlib.Path(temp_dir) / "daily-quota.json"
            first = datetime(2026, 8, 19, 8, tzinfo=timezone.utc).astimezone()
            MODULE.record_daily_weekly_quota_usage(20, now=first, cache_path=cache)
            MODULE.record_daily_weekly_quota_usage(24, now=first.replace(hour=17), cache_path=cache)
            next_day = first.replace(day=20, hour=8)
            result = MODULE.record_daily_weekly_quota_usage(26, now=next_day, cache_path=cache)
            self.assertEqual(result["usedPercent"], 0)
            self.assertEqual(result["trackingStartedAt"], int(next_day.timestamp()))

    def test_build_today_weekly_quota_requires_exact_week_window(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache = pathlib.Path(temp_dir) / "daily-quota.json"
            result = MODULE.build_today_weekly_quota_usage(FIXTURE["limits"], cache_path=cache)
            self.assertIsNotNone(result)
            limits = deepcopy(FIXTURE["limits"])
            limits["rateLimits"]["primary"]["windowDurationMins"] = 300
            limits["rateLimitsByLimitId"]["codex"]["primary"]["windowDurationMins"] = 300
            self.assertIsNone(MODULE.build_today_weekly_quota_usage(limits, cache_path=cache))

    def test_extracts_official_tokens_from_exact_date_bucket(self):
        tokens = MODULE.extract_today_tokens(FIXTURE["usage"], day="2026-08-10")
        self.assertEqual(tokens, 45678)

    def test_missing_usage_is_unknown_not_zero(self):
        self.assertIsNone(MODULE.extract_today_tokens(None, day="2026-08-10"))

    def test_missing_day_in_available_buckets_is_unknown(self):
        tokens = MODULE.extract_today_tokens(FIXTURE["usage"], day="2026-08-11")
        self.assertIsNone(tokens)

    def test_local_token_events_are_summed_by_event_day(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            sessions = pathlib.Path(temp_dir)
            log = sessions / "rollout.jsonl"
            records = [
                {
                    "timestamp": "2026-08-10T02:00:00Z",
                    "type": "event_msg",
                    "payload": {"type": "token_count", "info": {"last_token_usage": {"total_tokens": 25000}}},
                },
                {
                    "timestamp": "2026-08-10T03:00:00Z",
                    "type": "event_msg",
                    "payload": {"type": "token_count", "info": {"last_token_usage": {"total_tokens": 20474}}},
                },
            ]
            log.write_text("\n".join(__import__("json").dumps(item) for item in records) + "\n", encoding="utf-8")
            tokens = MODULE.read_local_tokens_for_day(datetime(2026, 8, 10, tzinfo=timezone.utc).astimezone().date(), sessions)
            self.assertEqual(tokens, 45474)

    def test_default_scan_includes_archived_sessions_and_deduplicates_moved_events(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            codex_home = pathlib.Path(temp_dir)
            sessions = codex_home / "sessions"
            archived = codex_home / "archived_sessions"
            sessions.mkdir()
            archived.mkdir()
            shared = '{"timestamp":"2026-08-10T02:00:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"total_tokens":25000}}}}\n'
            (sessions / "rollout-shared.jsonl").write_text(shared, encoding="utf-8")
            (archived / "rollout-shared.jsonl").write_text(shared, encoding="utf-8")
            (archived / "rollout-archived.jsonl").write_text(
                '{"timestamp":"2026-08-10T03:00:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"total_tokens":20474}}}}\n',
                encoding="utf-8",
            )
            target = datetime(2026, 8, 10, tzinfo=timezone.utc).astimezone().date()
            with patch.dict("os.environ", {"CODEX_HOME": str(codex_home)}):
                tokens = MODULE.read_local_tokens_for_day(target)
            self.assertEqual(tokens, 45474)

    def test_local_token_cache_survives_session_disappearing_after_restart(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            sessions = root / "sessions"
            sessions.mkdir()
            cache = root / "daily-local-token-cache.json"
            log = sessions / "rollout-before-restart.jsonl"
            log.write_text(
                '{"timestamp":"2026-08-10T02:00:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"total_tokens":50000}}}}\n',
                encoding="utf-8",
            )
            target = datetime(2026, 8, 10, tzinfo=timezone.utc).astimezone().date()
            before = MODULE.read_local_tokens_for_day(target, sessions, cache_path=cache)
            log.unlink()
            after = MODULE.read_local_tokens_for_day(target, sessions, cache_path=cache)
            self.assertEqual(before, 50000)
            self.assertEqual(after, 50000)

    def test_local_token_cache_adds_cumulative_growth_after_log_truncation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            sessions = root / "sessions"
            sessions.mkdir()
            cache = root / "daily-local-token-cache.json"
            log = sessions / "rollout-resumed.jsonl"
            log.write_text(
                '{"timestamp":"2026-08-10T02:00:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"total_tokens":50000},"total_token_usage":{"total_tokens":100000}}}}\n',
                encoding="utf-8",
            )
            target = datetime(2026, 8, 10, tzinfo=timezone.utc).astimezone().date()
            self.assertEqual(MODULE.read_local_tokens_for_day(target, sessions, cache_path=cache), 50000)
            log.write_text(
                '{"timestamp":"2026-08-10T03:00:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"total_tokens":20000},"total_token_usage":{"total_tokens":120000}}}}\n',
                encoding="utf-8",
            )
            self.assertEqual(MODULE.read_local_tokens_for_day(target, sessions, cache_path=cache), 70000)

    def test_weekend_comparison_falls_back_to_friday(self):
        target, fallback = MODULE.previous_reporting_day(datetime(2026, 8, 10).date())
        self.assertEqual(target.isoformat(), "2026-08-07")
        self.assertTrue(fallback)

    def test_usage_stats_mix_official_history_with_local_today(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            sessions = pathlib.Path(temp_dir)
            log = sessions / "rollout.jsonl"
            log.write_text(
                '{"timestamp":"2026-08-10T02:00:00Z","type":"event_msg","payload":{"type":"token_count","info":{"last_token_usage":{"total_tokens":50000}}}}\n',
                encoding="utf-8",
            )
            stats = MODULE.build_usage_stats(
                FIXTURE["usage"],
                now=datetime(2026, 8, 10, 10, tzinfo=timezone.utc).astimezone(),
                sessions_root=sessions,
            )
            self.assertEqual(stats["comparisonDate"], "2026-08-07")
            self.assertIsNone(stats["comparisonTokens"])
            self.assertEqual(stats["weekTokens"], 50000)
            self.assertEqual(stats["monthTokens"], 51200)

    def test_wan_format_rounds_half_up_to_one_decimal(self):
        self.assertEqual(MODULE._format_tokens_wan(455474), "45.5万")
        self.assertEqual(MODULE._format_tokens_wan(10500), "1.1万")

    def test_token_format_switches_to_yi_and_wan_at_one_hundred_million(self):
        self.assertEqual(MODULE._format_tokens_wan(99_999_499), "9999.9万")
        self.assertEqual(MODULE._format_tokens_wan(100_000_000), "1亿")
        self.assertEqual(MODULE._format_tokens_wan(123_456_000), "1亿2345.6万")
        self.assertEqual(MODULE._format_tokens_wan(199_999_999), "2亿")
        self.assertEqual(MODULE._format_tokens_wan(200_352_000), "2亿35.2万")
        self.assertEqual(MODULE._format_tokens_wan(1_234_567_000), "12亿3456.7万")

    def test_live_official_usage_is_cached_and_reused_on_failure(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            cache = root / "official.json"
            sessions = root / "sessions"
            sessions.mkdir()
            now = datetime(2026, 8, 10, 10, tzinfo=timezone.utc).astimezone()
            live_usage = {
                "dailyUsageBuckets": [
                    {"startDate": "2026-08-07", "tokens": 120000},
                    {"startDate": "2026-08-09", "tokens": 30000},
                ]
            }
            fresh = MODULE.build_usage_stats(live_usage, now=now, sessions_root=sessions, cache_path=cache)
            self.assertTrue(cache.is_file())
            self.assertFalse(fresh["officialIsCached"])
            self.assertIsNone(fresh["officialCacheFetchedAt"])

            cached = MODULE.build_usage_stats(None, now=now, sessions_root=sessions, cache_path=cache)
            self.assertTrue(cached["officialIsCached"])
            self.assertEqual(cached["officialCacheFetchedAt"], int(now.timestamp()))
            self.assertEqual(cached["comparisonTokens"], 120000)
            self.assertEqual(cached["monthOfficialTokens"], 150000)

    def test_first_run_without_official_cache_is_unknown_not_zero(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            sessions = root / "sessions"
            sessions.mkdir()
            stats = MODULE.build_usage_stats(
                None,
                now=datetime(2026, 8, 10, 10, tzinfo=timezone.utc).astimezone(),
                sessions_root=sessions,
                cache_path=root / "missing-cache.json",
            )
            self.assertIsNone(stats["comparisonTokens"])
            self.assertIsNone(stats["weekOfficialTokens"])
            self.assertIsNone(stats["monthOfficialTokens"])
            self.assertFalse(stats["officialIsCached"])

    def test_live_recovery_clears_cached_state_and_replaces_cache(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = pathlib.Path(temp_dir)
            cache = root / "official.json"
            sessions = root / "sessions"
            sessions.mkdir()
            first_now = datetime(2026, 8, 10, 9, tzinfo=timezone.utc).astimezone()
            second_now = datetime(2026, 8, 10, 10, tzinfo=timezone.utc).astimezone()
            MODULE.build_usage_stats(
                {"dailyUsageBuckets": [{"startDate": "2026-08-07", "tokens": 100000}]},
                now=first_now,
                sessions_root=sessions,
                cache_path=cache,
            )
            recovered = MODULE.build_usage_stats(
                {"dailyUsageBuckets": [{"startDate": "2026-08-07", "tokens": 200000}]},
                now=second_now,
                sessions_root=sessions,
                cache_path=cache,
            )
            self.assertFalse(recovered["officialIsCached"])
            self.assertEqual(recovered["comparisonTokens"], 200000)
            cached, fetched_at = MODULE._load_official_usage_cache(cache)
            self.assertEqual(cached[datetime(2026, 8, 7).date()], 200000)
            self.assertEqual(fetched_at, int(second_now.timestamp()))

    def test_week_and_month_show_official_and_today_separately(self):
        data = deepcopy(FIXTURE)
        data["usageStats"] = {
            "todayTokens": 501000,
            "comparisonDate": "2026-08-07",
            "comparisonLabel": "上周五",
            "comparisonTokens": 100000,
            "weekOfficialTokens": 1501000,
            "monthOfficialTokens": 3501000,
        }
        output = MODULE.render_markdown(data)
        self.assertIn("本周 Tokens：**150.1万（官方历史） + 50.1万（今日实时）**", output)
        self.assertIn("本月 Tokens：**350.1万（官方历史） + 50.1万（今日实时）**", output)

    def test_cached_markdown_marks_only_official_values_and_shows_cache_time_once(self):
        data = deepcopy(FIXTURE)
        data["usageStats"] = {
            "todayTokens": 501000,
            "comparisonDate": "2026-08-07",
            "comparisonLabel": "上周五",
            "comparisonTokens": 100000,
            "weekOfficialTokens": 1501000,
            "monthOfficialTokens": 3501000,
            "officialIsCached": True,
            "officialCacheFetchedAt": 1786328431,
        }
        output = MODULE.render_markdown(data)
        self.assertIn("ⓘ（数据缓存时间", output)
        self.assertEqual(output.count("数据缓存时间"), 1)
        self.assertIn("**🟡 150.1万（官方历史） + 50.1万（今日实时）**", output)
        self.assertIn("今日 Tokens（本机实时）：**50.1万**", output)

    def test_no_cache_markdown_shows_unknown_official_values(self):
        data = deepcopy(FIXTURE)
        data["usageStats"] = {
            "todayTokens": 501000,
            "comparisonDate": "2026-08-07",
            "comparisonLabel": "上周五",
            "comparisonTokens": None,
            "weekOfficialTokens": None,
            "monthOfficialTokens": None,
            "officialIsCached": False,
        }
        output = MODULE.render_markdown(data)
        self.assertIn("上周五 Tokens（官方 · 2026-08-07）：**暂无数据**", output)
        self.assertIn("本周 Tokens：**暂无数据（官方历史） + 50.1万（今日实时）**", output)
        self.assertNotIn("数据缓存时间", output)

    def test_show_email(self):
        output = MODULE.render_markdown(FIXTURE, show_email=True)
        self.assertIn("example.user@example.com", output)

if __name__ == "__main__":
    unittest.main()
