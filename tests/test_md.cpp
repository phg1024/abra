// The screen's Markdown parser (firmware/agentkeypad/md.h) on the Mac:
//   c++ -std=c++17 -I firmware/agentkeypad tests/test_md.cpp -o /tmp/test_md && /tmp/test_md
#include <cstdio>
#include "md.h"

static int fails = 0;
#define CHECK(c, what)                                         \
  do {                                                         \
    if (c) printf("ok   %s\n", what);                          \
    else { printf("FAIL %s (line %d)\n", what, __LINE__); fails++; } \
  } while (0)

static std::string dump(const std::vector<md::Span> &sp) {   // "b:bold|c:code|..." for checking
  const char *tag = "bclm";
  std::string r;
  for (auto &s : sp) {
    if (!r.empty()) r += "|";
    r += s.style == md::BODY ? std::string("") : std::string(1, tag[s.style - 1]) + ":";
    r += s.text;
  }
  return r;
}

int main() {
  using namespace md;
  auto L = parse("# 标题 #\n## Plan\nplain **bold** and `code` here");
  CHECK(L.size() == 3, "three lines");
  CHECK(L[0].kind == HEADING && L[0].level == 1 && dump(L[0].spans) == "b:标题", "h1, closing #s dropped, bold");
  CHECK(L[1].kind == HEADING && L[1].level == 2, "h2");
  CHECK(dump(L[2].spans) == "plain |b:bold| and |c:code| here", "bold and inline code");

  L = parse("- one\n  - two\n* three\n1. first\n12) twelfth");
  CHECK(L[0].kind == BULLET && L[0].level == 0, "bullet");
  CHECK(L[1].kind == BULLET && L[1].level == 1, "nested bullet by indent");
  CHECK(L[2].kind == BULLET, "* bullet");
  CHECK(L[3].kind == NUMBER && L[3].marker == "1." && dump(L[3].spans) == "first", "numbered");
  CHECK(L[4].kind == NUMBER && L[4].marker == "12.", "12) numbered");

  L = parse("text\n```python\nx = 1  # **not bold**\n\n  y\n```\nafter");
  CHECK(L.size() == 5, "fence lines dropped, blank kept inside");
  CHECK(L[1].kind == CODE && dump(L[1].spans) == "c:x = 1  # **not bold**", "code block is literal");
  CHECK(L[2].kind == CODE && L[3].kind == CODE && dump(L[3].spans) == "c:  y", "code keeps indent and blank lines");
  CHECK(L[4].kind == PARA, "back to text after the fence");

  L = parse("> quoted *word*\n>> deeper\n---\n***");
  CHECK(L[0].kind == QUOTE && L[0].level == 0 && dump(L[0].spans) == "quoted word", "quote, italic markers dropped");
  CHECK(L[1].kind == QUOTE && L[1].level == 1, "nested quote");
  CHECK(L[2].kind == RULE && L[3].kind == RULE, "rules");

  L = parse("see [the docs](https://x.y/z) and ![logo](a.png), ~~old~~");
  CHECK(dump(L[0].spans) == "see |l:the docs| and |l:logo|, |m:old", "links show text, strike is muted");

  L = parse("| a | **b** |\n|---|:--:|\n| 1 | 2 |");
  CHECK(L.size() == 2 && L[0].kind == TABLE, "table: separator row dropped");
  CHECK(dump(L[0].spans) == "a|m:  \xC2\xB7  |b:b", "table cells joined by a muted dot");

  L = parse("snake_case_name and 2*3*4 and a * b and \\*literal\\* and **unclosed");
  CHECK(dump(L[0].spans) == "snake_case_name and 2*3*4 and a * b and *literal* and **unclosed",
        "identifiers, arithmetic, escapes and unclosed markers stay as written");

  L = parse("- [ ] todo\n- [x] done");
  CHECK(L[0].marker == "\xE2\x96\xA1" && dump(L[0].spans) == "todo", "task box");
  CHECK(L[1].marker == "\xE2\x88\x9A", "task done");

  L = parse("**bold with `code` inside**");
  CHECK(dump(L[0].spans) == "b:bold with |c:code|b: inside", "code inside bold");

  L = parse("a\n\n\n\nb\n\n");
  CHECK(L.size() == 3 && L[1].kind == BLANK, "blank runs collapse, trailing blanks dropped");

  CHECK(plain("## Done\n\n- fixed **the bug**\n- `make test` passes\n---\n1. next") ==
            "Done fixed the bug make test passes 1. next", "plain text for the cards");
  CHECK(plain("") == "" && parse("").empty(), "empty");

  printf(fails ? "\n%d FAILED\n" : "\nALL OK\n", fails);
  return fails ? 1 : 0;
}
