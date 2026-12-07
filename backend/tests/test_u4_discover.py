"""U4：就业报告候选发现工具回归（纯解析逻辑，离线）。"""

import scripts.discover_employment_reports as DR


def test_candidate_entry_urls():
    urls = DR.candidate_entry_urls(" job.example.edu.cn ")
    assert "https://job.example.edu.cn/" in urls
    assert any("/jyw/" in u for u in urls)
    assert DR.candidate_entry_urls("") == []


def test_parse_report_links():
    html = """
    <ul>
      <li><a href="/info/2024/xxgk.htm">2024届毕业生就业质量年度报告</a></li>
      <li><a href="https://job.example.edu.cn/rpt.pdf">毕业生就业质量报告</a></li>
      <li><a href="/news/1.htm">校园新闻</a></li>
      <li><a href="/info/2024/xxgk.htm">就业质量年度报告（重复）</a></li>
    </ul>
    """
    links = DR.parse_report_links(html, "https://job.example.edu.cn/xxgk/")
    urls = [x["url"] for x in links]
    assert "https://job.example.edu.cn/info/2024/xxgk.htm" in urls
    assert "https://job.example.edu.cn/rpt.pdf" in urls
    assert all("news" not in u for u in urls)
    assert len(urls) == len(set(urls))  # 去重


def test_parse_report_links_no_match():
    assert DR.parse_report_links("<a href='/x'>招生简章</a>", "https://x.edu.cn") == []


def test_enrolled_universities():
    us = DR.enrolled_universities()
    assert "湖北工程学院" in us and len(us) >= 20
