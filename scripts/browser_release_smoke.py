"""Optional Chromium smoke. Requires a separately installed Playwright runtime."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    p=argparse.ArgumentParser(description="Kiểm 12 workspace trên Chromium cục bộ.")
    p.add_argument("url")
    p.add_argument("--browser",default="/usr/bin/chromium")
    p.add_argument("--screenshots",type=Path)
    p.add_argument("--expect",choices=("synthetic","real"),default="synthetic")
    p.add_argument("--check-datasets",action="store_true")
    args=p.parse_args()
    errors=[]
    failed=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.browser,headless=True,args=["--no-sandbox"])
        page=browser.new_page(viewport={"width":1440,"height":1030},device_scale_factor=1)
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.on("response",lambda response:failed.append(response.status) if response.status>=400 else None)
        page.goto(args.url,wait_until="networkidle")
        page.get_by_role("heading",name="Tổng quan thị trường").wait_for()
        assert page.locator("#dataMode").inner_text()==("FIXTURE TỔNG HỢP" if args.expect=="synthetic" else "DỮ LIỆU ĐÃ LƯU")
        page.get_by_role("img",name="Nến đã đóng").wait_for()
        if args.check_datasets:
            assert page.locator("#dataset option").count()>=2
            page.locator("#dataset").select_option("1")
            page.get_by_role("img",name="Nến đã đóng").wait_for()
            page.locator("#dataset").select_option("0")
            page.get_by_role("img",name="Nến đã đóng").wait_for()
        if args.screenshots:
            args.screenshots.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=args.screenshots/"overview.png",full_page=True)
        titles=page.locator("nav button span:nth-child(2)").all_text_contents()
        assert len(titles)==12
        for title in titles:
            page.get_by_role("button",name=title,exact=False).first.click()
            page.get_by_role("heading",name=title,exact=True).wait_for()
            page.wait_for_load_state("networkidle")
        page.get_by_role("button",name="18 họ SNA").click()
        page.get_by_role("heading",name="Chẩn đoán mật độ ứng viên").wait_for()
        assert page.locator("#content tbody").first.locator("tr").count()==18
        page.get_by_role("button",name="Xem thống kê hậu nghiệm").click()
        page.get_by_text("Censor khi kết thúc run",exact=True).wait_for()
        if args.screenshots:
            page.screenshot(path=args.screenshots/"diagnostics.png",full_page=True)
        page.get_by_role("button",name="Case Library và replay").click()
        page.get_by_role("button",name="Mở",exact=True).first.click()
        page.get_by_text("Giả thuyết cạnh tranh").wait_for()
        assert page.get_by_role("link",name="JSON",exact=True).count()==1
        assert page.get_by_role("link",name="MD",exact=True).count()==1
        with page.expect_download():
            page.get_by_role("link",name="JSON",exact=True).click()
        with page.expect_download():
            page.get_by_role("link",name="MD",exact=True).click()
        assert not page.get_by_text("Hậu nghiệm ·",exact=False).count()
        page.locator("#cursor").evaluate("(el) => {el.value=0;el.dispatchEvent(new Event('change'));}")
        page.get_by_text("Chưa có ứng viên ở phạm vi và bộ lọc này.",exact=True).wait_for()
        page.set_viewport_size({"width":390,"height":844})
        page.locator("#cursor").evaluate("(el) => {el.value=1000;el.dispatchEvent(new Event('change'));}")
        page.get_by_role("button",name="Tổng quan thị trường").click()
        page.get_by_role("img",name="Nến đã đóng").wait_for()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors,errors
        assert not failed,failed
        print(json.dumps({"mode":args.expect,"workspaces":len(titles),"families":18,"diagnostics":True,
                          "json_md_downloads":2,"cursor_masks_later_cases":True,
                          "dataset_switch":args.check_datasets,"mobile_width":390,"js_errors":0,"http_errors":0}))
        browser.close()


if __name__=="__main__":
    main()
