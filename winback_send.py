#!/usr/bin/env python3
"""花海流失用户挽回邮件发送脚本（2026-12-08 部署版）。

跑在 GitHub Actions 里，复用仓库 wowhulson/jichangtuijian 已有的
secrets.BREVO_API_KEY（与每日推广邮件同一通道）。只发送 pending 名单
（环境变量 WINBACK_PENDING 指向的文件，默认 winback_pending.json）里的人，
逐人填入其到期日，文案为 2026-11-22 已批准的无优惠原价提醒。

结果写入 winback_results.json：只记录邮箱的 sha256 前 10 位 + 成败，
不把客户邮箱明文留在仓库里（本地按哈希对账）。每发一封即落盘，
中途崩溃也不丢已发记录。

用法（Actions 内）：
  BREVO_API_KEY=... python winback_send.py [--dry-run]
"""
import hashlib
import json
import os
import sys
import time

SENDER = {"name": "花海运营中心", "email": "hc@alhpool.com"}
SUBJECT = "您的花海套餐已到期，续费后立即恢复"
BODY_TEMPLATE = """您好，您的花海套餐已经到期，节点目前无法使用。

续费入口（任选其一，登录原账号续费即可）：
- web1.huahai.wang
- 花海.com

续费后立即恢复使用，原账号和订阅不用重新配置。套餐价格不变，续费时按页面显示为准。

如果您已经续费，请忽略这封邮件。如有问题，可通过网站联系客服。

花海"""


def h10(email):
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()[:10]


def load_pending():
    path = os.environ.get("WINBACK_PENDING", "winback_pending.json")
    with open(path, encoding="utf-8") as f:
        rows = json.load(f)
    # 每行: {"email": ..., "expiry": "2026-10-01", "plan": "轻量"}
    assert isinstance(rows, list) and rows, "pending list empty"
    return rows


def send_one(api, row):
    import sib_api_v3_sdk
    from sib_api_v3_sdk.rest import ApiException

    mail = sib_api_v3_sdk.SendSmtpEmail(
        sender=SENDER,
        to=[{"email": row["email"]}],
        subject=SUBJECT,
        text_content=BODY_TEMPLATE.format(expiry=row["expiry"]),
    )
    try:
        resp = api.send_transac_email(mail)
        return {"h": h10(row["email"]), "ok": True,
                "message_id": getattr(resp, "message_id", None)}
    except ApiException as e:
        return {"h": h10(row["email"]), "ok": False, "error": str(e)[:300]}


def main():
    dry = "--dry-run" in sys.argv
    rows = load_pending()
    print(f"pending: {len(rows)}")
    if dry:
        for r in rows[:3]:
            print("DRY", r["email"], r["expiry"])
        print(BODY_TEMPLATE.format(expiry=rows[0]["expiry"]))
        return
    import sib_api_v3_sdk

    cfg = sib_api_v3_sdk.Configuration()
    cfg.api_key["api-key"] = os.environ["BREVO_API_KEY"]
    api = sib_api_v3_sdk.TransactionalEmailsApi(sib_api_v3_sdk.ApiClient(cfg))
    results = []
    for i, r in enumerate(rows):
        results.append(send_one(api, r))
        with open("winback_results.json", "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        if i < len(rows) - 1:
            time.sleep(1)
    ok = sum(1 for r in results if r["ok"])
    print(f"sent ok: {ok}/{len(results)}")


if __name__ == "__main__":
    main()
