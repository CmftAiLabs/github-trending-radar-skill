import unittest

from scripts.fetch_trending import parse_trending_html


SAMPLE_HTML = """
<article class="Box-row">
  <h2><a href="/owner/repo-one"> owner / repo-one </a></h2>
  <p> A useful AI agent framework. </p>
  <span itemprop="programmingLanguage">Python</span>
  <a href="/owner/repo-one/stargazers">1,234</a>
  <a href="/owner/repo-one/forks">56</a>
</article>
<article class="Box-row">
  <h2><a href="/acme/repo-two"> acme / repo-two </a></h2>
  <p> Knowledge graph toolkit. </p>
  <span itemprop="programmingLanguage">TypeScript</span>
</article>
"""


class ParseTrendingHtmlTest(unittest.TestCase):
    def test_parse_repos(self):
        repos = parse_trending_html(SAMPLE_HTML, period="daily", top_n=10)

        self.assertEqual(len(repos), 2)
        self.assertEqual(repos[0].full_name, "owner/repo-one")
        self.assertEqual(repos[0].language, "Python")
        self.assertEqual(repos[0].stars_text, "1,234")
        self.assertEqual(repos[1].html_url, "https://github.com/acme/repo-two")


if __name__ == "__main__":
    unittest.main()
