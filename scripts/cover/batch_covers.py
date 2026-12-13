#!/usr/bin/env python3
"""批量换封面 2026-12-10：给 out/ 待发包按定版规范出新封面 cover.png。
- 从成片真实截帧（多候选挑信息量最大、非黑帧）
- 写 cover.json -> 跑 cover_gen.py -> cover.png (1080x1440)
- 旧封面改名 *_cover_legacy.* 备份，不删
- douyin_publish_info.txt 里封面文件名更新为 cover.png（无记录则追加一行）
- 产出 batch_report.md / batch_report.json
"""
import json, os, re, shutil, subprocess, sys
from PIL import Image, ImageStat

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "out")
GEN = os.path.join(ROOT, "scripts", "cover", "cover_gen.py")

CFG = {
 "appflowy-notion-alt": {"template":"stars","star":"8.0万星","main":"平替Notion","sub":"开源免费自托管"},
 "artcraft-ai-director": {"template":"stars","star":"4.3万星","main":"摆人偶拍电影","sub":"告别抽卡做动画"},
 "benjamin-franklin-13-virtues": {"template":"result","main":"富兰克林\n自律清单","checklist":["20岁写下13条","300年后还封神","普通人直接抄"],"star":"13条清单","sub":"照着做就行"},
 "blood-test-50-cancers-2026": {"template":"hook","badge":"自 然 杂 志","main":"一管血查癌","sub":"50种癌早筛","left_name":"现在体检","right_name":"一管血","left_tag":"抽血","right_tag":"查50癌","note":"自然杂志聚焦 · 离临床还有多远","cta":"结果多近了"},
 "browser-use-ai-web": {"template":"stars","star":"12.3万星","badge":"神 器","main":"AI自己开网页","sub":"替你干活"},
 "crossdesk-remote": {"template":"stars","star":"1.1万星","main":"免费远控","sub":"开源平替收费远控"},
 "decision-fatigue-trap": {"template":"hook","badge":"心 理 学","main":"晚上别做决定","sub":"大脑早就没电","left_name":"白天","right_name":"晚上","left_tag":"清醒","right_tag":"冲动","note":"决策疲劳 · 越晚越容易冲动花钱","cta":"你中招了吗"},
 "dsh-go-mobile": {"template":"stars","star":"3.8万星","main":"AI装进口袋","sub":"手机也能跑智能体"},
 "dsh-tutorial-pro": {"template":"stars","star":"28.9万星","main":"保姆级教程","sub":"6步玩转DeepSeek"},
 "feynman-learning-method": {"template":"result","main":"费曼学习法\n别再假装学","checklist":["讲给别人听","卡住就回炉","简单说清楚"],"star":"诺奖得主","sub":"90%努力是假学"},
 "filee-263-converter": {"template":"stars","star":"3.3万星","main":"270种格式","sub":"断网也能秒转"},
 "fish-speech-voice-clone": {"template":"stars","star":"3.4万星","main":"10秒克隆声音","sub":"免费克隆任何声音"},
 "genoffice-ai-office": {"template":"stars","star":"1.3万星","main":"平替办公全家桶","sub":"免费不用订阅"},
 "gigabit-wifi-trap": {"template":"hook","badge":"实 测","main":"千兆还卡？","sub":"漏改2个设置","left_name":"千兆宽带","right_name":"实际网速","left_tag":"已升级","right_tag":"还卡顿","note":"90%的人漏改路由器这2个设置","cta":"进来对答案"},
 "happywan-vs-seedance": {"template":"vs","left_label":"免费的","right_label":"收费的","left_name":"HappyWan","right_name":"Seedance","left_tag":"0 元","right_tag":"要花钱","main":"免费的打贵的","sub":"居然打平了？","badge":"实 测 对 比"},
 "hyperframes-ai-editor": {"template":"stars","star":"9.5万星","main":"开源剪辑神器","sub":"平替收费剪辑软件"},
 "hypit-viral-cloner": {"template":"stars","star":"3.2万星","main":"一键复刻爆款","sub":"照着爆款直接抄"},
 "life_peak_full_zh": {"template":"hook","badge":"麻 省 理 工","main":"人生巅峰几岁","sub":"5万人研究颠覆","left_name":"你以为","right_name":"真相","left_tag":"30岁","right_tag":"颠覆认知","note":"麻省理工5万人研究 · 彻底颠覆认知","cta":"答案想不到"},
 "liveportrait-photo-alive": {"template":"stars","star":"1.9万星","main":"照片动起来","sub":"人物猫狗都能活"},
 "lyra2-photo-to-3d-world": {"template":"hook","badge":"英 伟 达 开 源","main":"照片秒变3D","sub":"走进照片里","left_name":"普通照片","right_name":"3D世界","left_tag":"2D","right_tag":"可走进","note":"一张照片 · 生成可探索的3D世界","cta":"点开看效果"},
 "midnight-wakeup-trap": {"template":"hook","badge":"科 普","main":"凌晨3点醒","sub":"越看手机越难睡","left_name":"困意","right_name":"手机","left_tag":"想睡","right_tag":"清醒","note":"为什么总在凌晨3点准时醒来","cta":"原因在这"},
 "naval-ravikant-8-rules": {"template":"result","main":"纳瓦尔\n8句清醒话","checklist":["财富真话","写给普通人","句句能抄"],"star":"8句真话","sub":"硅谷哲人"},
 "open-autoglm-phone": {"template":"stars","star":"2.7万星","main":"一句话控手机","sub":"AI自动操作手机"},
 "opendesign-ai-studio": {"template":"stars","star":"11万星","main":"本地设计工作台","sub":"AI全能设计免费"},
 "opengym-fitness-app": {"template":"stars","star":"2.5万星","main":"免费健身记录","sub":"零订阅开源应用"},
 "openmanus-ai-agent": {"template":"stars","star":"5.9万星","main":"AI员工搬回家","sub":"零门槛免费用"},
 "openwork-cowork-alt": {"template":"stars","star":"2.5万星","main":"平替AI办公","sub":"开源免费助手"},
 "post-lunch-food-coma": {"template":"hook","badge":"科 普","main":"午饭后犯困","sub":"3招下午不困","left_name":"吃饱","right_name":"犯困","left_tag":"正常","right_tag":"有解","note":"为什么吃完午饭眼皮就打架","cta":"3招解决"},
 "poteto-lauren-prompts": {"template":"result","main":"4句狠话\n省41%额度","checklist":["4句狠话提示词","实测省41%额度","清单直接抄"],"star":"497万围观","sub":"提示词清单"},
 "ppt-master-native": {"template":"stars","star":"8.2万星","main":"AI做原生PPT","sub":"生成可编辑幻灯片"},
 "qwen-code-agent": {"template":"stars","star":"3.1万星","main":"阿里编程助手","sub":"开源全能写代码"},
 "self_checkout_full_zh": {"template":"hook","badge":"心 理 学","main":"拒绝自助结账","sub":"他们看穿3真相","left_name":"商家","right_name":"顾客","left_tag":"省人工","right_tag":"看穿了","note":"心理学揭秘 · 不是固执","cta":"3个真相"},
 "spotlight_effect_full_zh": {"template":"hook","badge":"聚 光 灯 效 应","main":"你尴尬3年","sub":"别人5秒就忘","left_name":"你以为","right_name":"实际上","left_tag":"社死","right_tag":"没人记得","note":"拆解聚光灯效应 · 别再内耗","cta":"进来松口气"},
 "strata-local-ai": {"template":"stars","star":"5.6万星","main":"电脑跑大模型","sub":"3步抄作业教程"},
 "tesla-spacex-merger-collapse": {"template":"hook","badge":"突 发","main":"合并告吹","sub":"3.2万亿黄了","left_name":"特斯拉","right_name":"SpaceX","left_tag":"谈崩","right_tag":"告吹","note":"3.2万亿美元合并 · 谈崩了","cta":"发生了什么"},
 "trendradar-finance-monitor": {"template":"stars","star":"4.5万星","main":"自动盯盘神器","sub":"热搜推送到微信"},
 "unlimited-ocr-baidu": {"template":"stars","star":"3.3万星","main":"百度开源OCR","sub":"长文档一键识别"},
 "v2-sample-5-oss-alts": {"template":"result","main":"4个开源平替\n替掉收费软件","checklist":["免费平替4款","替掉收费软件","直接抄作业"],"star":"4个平替","sub":"省下一大笔"},
 "voicestudio-local-ai": {"template":"stars","star":"12万星","main":"断网克隆声音","sub":"本地配音不用网"},
 "vorssaint-mac-utils": {"template":"stars","star":"3.7万星","main":"Mac菜单栏神器","sub":"百宝箱工具合集"},
 "watermarks-remover-ai": {"template":"stars","star":"3.0万星","main":"一键去水印","sub":"隐形水印也能除"},
 "wordcraft-rust-word": {"template":"stars","star":"1.9万星","main":"平替Word","sub":"免费零广告文档"},
 "worldmonitor-global-intel": {"template":"stars","star":"9.1万星","main":"全球情报中心","sub":"装进浏览器盯世界"},
}

def duration(mp4):
    try:
        r = subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",mp4], capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip())
    except Exception:
        return 0.0

def pick_frame(mp4, pkg):
    dur = duration(mp4)
    times = [2.5, 3.5]
    if dur > 12: times.append(dur*0.35)
    if dur > 30: times.append(dur*0.6)
    best, bestscore = None, -1
    for i, t in enumerate(times):
        tmp = os.path.join(pkg, f"_frame_{i}.png")
        r = subprocess.run(["ffmpeg","-y","-v","error","-ss",str(t),"-i",mp4,"-frames:v","1",tmp], capture_output=True, timeout=60)
        if r.returncode != 0 or not os.path.exists(tmp):
            continue
        try:
            im = Image.open(tmp).convert("L")
            st = ImageStat.Stat(im)
            mean, std = st.mean[0], st.stddev[0]
            score = std if 15 < mean < 245 else -1
        except Exception:
            score = -1
        if score > bestscore:
            if best and os.path.exists(best): os.remove(best)
            best, bestscore = tmp, score
        else:
            if os.path.exists(tmp): os.remove(tmp)
    if best is None: return None
    dst = os.path.join(pkg, "cover_src.png")
    if os.path.exists(dst): os.remove(dst)
    os.rename(best, dst)
    return dst

def main():
    if not shutil.which("ffmpeg"):
        print("FATAL: ffmpeg not found"); sys.exit(2)
    rows = []
    for slug, cfg in CFG.items():
        pkg = os.path.join(OUT, slug)
        row = {"slug": slug, "template": cfg["template"], "main": cfg.get("main",""), "sub": cfg.get("sub",""), "star": cfg.get("star",""), "status": "", "note": ""}
        try:
            if not os.path.isdir(pkg):
                row["status"] = "FAIL"; row["note"] = "包目录不存在"; rows.append(row); continue
            mp4s = [f for f in os.listdir(pkg) if f.endswith("_final.mp4")]
            if not mp4s:
                row["status"] = "FAIL"; row["note"] = "无 *_final.mp4 成片"; rows.append(row); continue
            mp4 = os.path.join(pkg, sorted(mp4s)[0])
            # 备份旧封面
            backed = []
            for f in list(os.listdir(pkg)):
                if re.search(r"_cover(_landscape)?\.(jpe?g|png)$", f) or f == "cover.png":
                    stem, ext = os.path.splitext(f)
                    dst = os.path.join(pkg, stem + "_legacy" + ext)
                    if os.path.exists(dst):
                        row["note"] += f"旧封面 {f} 的备份名已存在，跳过改名; "
                    else:
                        os.rename(os.path.join(pkg, f), dst); backed.append(dst)
            if backed: row["note"] += "已备份旧封面: " + ", ".join(os.path.basename(b) for b in backed) + "; "
            # 截帧
            src = pick_frame(mp4, pkg)
            if src is None:
                row["status"] = "FAIL"; row["note"] += "截帧失败（候选帧全黑或ffmpeg出错）"; rows.append(row); continue
            c = dict(cfg); c["screenshot"] = src
            cj = os.path.join(pkg, "cover.json")
            with open(cj, "w", encoding="utf-8") as fh: json.dump(c, fh, ensure_ascii=False, indent=1)
            out_png = os.path.join(pkg, "cover.png")
            r = subprocess.run([sys.executable, GEN, "--config", cj, "--out", out_png], capture_output=True, text=True, timeout=120)
            if r.returncode != 0 or not os.path.exists(out_png):
                row["status"] = "FAIL"; row["note"] += "cover_gen 失败: " + (r.stderr or r.stdout)[-200:]; rows.append(row); continue
            with Image.open(out_png) as im:
                im_size = im.size
            expected_size = (1080, 1260) if cfg.get("template") == "channels_news" else (1080, 1440)
            qc = (im_size == expected_size)
            row["cover"] = "cover.png"
            row["qc_size"] = "PASS" if qc else f"FAIL {im_size} (expect {expected_size})"
            # 更新发布信息（不破坏 _cover_landscape，且已含 cover.png 时不重复追加）
            info = os.path.join(pkg, "douyin_publish_info.txt")
            if os.path.exists(info):
                with open(info, encoding="utf-8") as fh:
                    txt = fh.read()
                new = re.sub(r"[\w\-]*_cover(?:_legacy)?\.(?:jpe?g|png)", "cover.png", txt)
                if "cover.png" not in new:
                    new = new.rstrip() + "\n封面文件：cover.png（定版新封面）\n"
                if new != txt:
                    with open(info, "w", encoding="utf-8") as fh:
                        fh.write(new)
                    row["note"] += "发布信息已更新封面名; "
                else:
                    row["note"] += "发布信息已是 cover.png; "
            else:
                row["note"] += "无 douyin_publish_info.txt，未更新; "
            row["status"] = "OK" if qc else "FAIL"
        except Exception as e:
            row["status"] = "FAIL"; row["note"] += f"异常: {e}"
        rows.append(row)
        print(row["status"], slug, row["note"], flush=True)
    rep = os.path.join(ROOT, "scripts", "cover", "batch_report")
    with open(rep + ".json", "w", encoding="utf-8") as fh: json.dump(rows, fh, ensure_ascii=False, indent=1)
    with open(rep + ".md", "w", encoding="utf-8") as fh:
        fh.write("# 批量换封面报告 2026-12-10\n\n| 包 | 模板 | 主字 | 副字 | 星数 | 新封面 | 尺寸QC | 状态 | 备注 |\n|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            fh.write(f"| {r['slug']} | {r['template']} | {r.get('main','')} | {r.get('sub','')} | {r.get('star','')} | {r.get('cover','')} | {r.get('qc_size','')} | {r['status']} | {r['note']} |\n")
    ok = sum(1 for r in rows if r["status"] == "OK")
    print(f"DONE ok={ok} fail={len(rows)-ok} total={len(rows)}")

if __name__ == "__main__":
    main()
