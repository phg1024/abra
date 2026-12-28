// Simple Markdown for the screen (user, 12-27): an agent's reply, split into lines and styled spans. No Arduino here,
// so tests/test_md.cpp builds it on the Mac. What it knows: # headings, **bold** / __bold__, *italic* (shown plain:
// there is no italic font), `code`, ``` code blocks, - / * / + bullets (nested by indent), 1. numbered items,
// > quotes, --- rules, [text](url) links (text only), ~~strike~~ (muted), \ escapes, | tables | (cells in a row).
// One source line is one screen paragraph (agents' replies are written line by line).
#pragma once
#include <cctype>
#include <cstdint>
#include <string>
#include <vector>

namespace md {

enum Kind : uint8_t { PARA, HEADING, BULLET, NUMBER, QUOTE, CODE, RULE, TABLE, BLANK };
enum Style : uint8_t { BODY, BOLD, CODE_SPAN, LINK, MUTED };

struct Span {
  std::string text;
  Style style;
};

struct Line {
  Kind kind;
  uint8_t level;        // heading 1-6; list / quote nesting from 0 (quote: number of '>' - 1)
  std::string marker;   // a numbered item's "3."; a task item's box
  std::vector<Span> spans;
};

inline void addSpan(std::vector<Span> &out, const std::string &t, Style st) {
  if (t.empty()) return;
  if (!out.empty() && out.back().style == st) out.back().text += t;
  else out.push_back({t, st});
}

// inline markup of one line; `base` is BODY, or BOLD inside ** **
inline void inlineSpans(const std::string &s, std::vector<Span> &out, Style base = BODY) {
  std::string cur;
  size_t i = 0, n = s.size();
  auto flush = [&] {
    addSpan(out, cur, base);
    cur.clear();
  };
  while (i < n) {
    char c = s[i];
    if (c == '\\' && i + 1 < n && std::string("\\`*_~[]()#>|-!").find(s[i + 1]) != std::string::npos) {
      cur += s[i + 1];
      i += 2;
      continue;
    }
    if (c == '`') {
      size_t ticks = 1;
      while (i + ticks < n && s[i + ticks] == '`') ticks++;
      size_t e = s.find(std::string(ticks, '`'), i + ticks);
      if (e != std::string::npos) {
        std::string code = s.substr(i + ticks, e - i - ticks);
        if (code.size() >= 2 && code.front() == ' ' && code.back() == ' ') code = code.substr(1, code.size() - 2);
        flush();
        addSpan(out, code, CODE_SPAN);
        i = e + ticks;
        continue;
      }
    }
    if ((c == '*' || c == '_') && i + 1 < n && s[i + 1] == c) {   // **bold** / __bold__
      std::string mark(2, c);
      size_t e = s.find(mark, i + 2);
      if (e != std::string::npos && e > i + 2 && s[i + 2] != ' ' && s[e - 1] != ' ') {
        flush();
        inlineSpans(s.substr(i + 2, e - i - 2), out, BOLD);
        i = e + 2;
        continue;
      }
    }
    if (c == '~' && i + 1 < n && s[i + 1] == '~') {               // ~~strike~~
      size_t e = s.find("~~", i + 2);
      if (e != std::string::npos && e > i + 2) {
        flush();
        addSpan(out, s.substr(i + 2, e - i - 2), MUTED);
        i = e + 2;
        continue;
      }
    }
    if (c == '*' && i + 1 < n && s[i + 1] != ' ' && s[i + 1] != '*' &&   // *italic*: markers dropped (not 2*3*4)
        (i == 0 || !isalnum((unsigned char)s[i - 1]))) {
      size_t e = s.find('*', i + 1);
      if (e != std::string::npos && s[e - 1] != ' ') {
        flush();
        inlineSpans(s.substr(i + 1, e - i - 1), out, base);
        i = e + 1;
        continue;
      }
    }
    if (c == '[' || (c == '!' && i + 1 < n && s[i + 1] == '[')) {   // [text](url), ![alt](url)
      size_t b = c == '!' ? i + 1 : i;
      size_t close = s.find("](", b + 1);
      size_t end = close == std::string::npos ? close : s.find(')', close + 2);
      if (close != std::string::npos && end != std::string::npos && s.find('\n', b) > end) {
        flush();
        addSpan(out, s.substr(b + 1, close - b - 1), LINK);
        i = end + 1;
        continue;
      }
    }
    cur += c;
    i++;
  }
  flush();
}

inline std::string trim(const std::string &s) {
  size_t a = s.find_first_not_of(" \t\r"), b = s.find_last_not_of(" \t\r");
  return a == std::string::npos ? "" : s.substr(a, b - a + 1);
}

inline bool isRule(const std::string &t) {
  if (t.size() < 3) return false;
  char m = t[0];
  if (m != '-' && m != '*' && m != '_') return false;
  int cnt = 0;
  for (char c : t) {
    if (c == m) cnt++;
    else if (c != ' ') return false;
  }
  return cnt >= 3;
}

inline bool isTableSep(const std::string &t) {
  if (t.empty() || t[0] != '|') return false;
  bool dash = false;
  for (char c : t) {
    if (c == '-') dash = true;
    else if (c != '|' && c != ':' && c != ' ') return false;
  }
  return dash;
}

inline std::vector<Line> parse(const std::string &src) {
  std::vector<Line> out;
  bool fence = false;
  size_t pos = 0;
  while (pos <= src.size()) {
    size_t nl = src.find('\n', pos);
    std::string raw = src.substr(pos, nl == std::string::npos ? std::string::npos : nl - pos);
    pos = nl == std::string::npos ? src.size() + 1 : nl + 1;
    if (!raw.empty() && raw.back() == '\r') raw.pop_back();
    std::string t = trim(raw);
    if (t.rfind("```", 0) == 0 || t.rfind("~~~", 0) == 0) {
      fence = !fence;
      continue;
    }
    if (fence) {
      std::string code;
      for (char c : raw) code += c == '\t' ? std::string("    ") : std::string(1, c);
      out.push_back({CODE, 0, "", {{code, CODE_SPAN}}});
      continue;
    }
    if (t.empty()) {
      if (!out.empty() && out.back().kind != BLANK) out.push_back({BLANK, 0, "", {}});
      continue;
    }
    size_t ind = 0;
    while (ind < raw.size() && (raw[ind] == ' ' || raw[ind] == '\t')) ind += 1;
    uint8_t level = (uint8_t)(ind / 2 > 3 ? 3 : ind / 2);
    Line ln{PARA, 0, "", {}};
    if (t[0] == '#') {
      size_t h = 0;
      while (h < t.size() && t[h] == '#') h++;
      if (h <= 6 && h < t.size() && t[h] == ' ') {
        std::string rest = trim(t.substr(h + 1));
        while (!rest.empty() && rest.back() == '#') rest.pop_back();
        ln.kind = HEADING;
        ln.level = (uint8_t)h;
        inlineSpans(trim(rest), ln.spans, BOLD);
        out.push_back(ln);
        continue;
      }
    }
    if (isRule(t)) {
      out.push_back({RULE, 0, "", {}});
      continue;
    }
    if (isTableSep(t)) continue;
    if ((t[0] == '-' || t[0] == '*' || t[0] == '+') && t.size() > 1 && t[1] == ' ') {
      std::string rest = trim(t.substr(2));
      ln.kind = BULLET;
      ln.level = level;
      if (rest.rfind("[ ] ", 0) == 0 || rest.rfind("[x] ", 0) == 0 || rest.rfind("[X] ", 0) == 0) {
        ln.marker = rest[1] == ' ' ? "\xE2\x96\xA1" : "\xE2\x88\x9A";   // □ / √ (both in GB2312)
        rest = rest.substr(4);
      }
      inlineSpans(rest, ln.spans);
      out.push_back(ln);
      continue;
    }
    size_t d = 0;
    while (d < t.size() && d < 3 && t[d] >= '0' && t[d] <= '9') d++;
    if (d > 0 && d + 1 < t.size() && (t[d] == '.' || t[d] == ')') && t[d + 1] == ' ') {
      ln.kind = NUMBER;
      ln.level = level;
      ln.marker = t.substr(0, d) + ".";
      inlineSpans(trim(t.substr(d + 2)), ln.spans);
      out.push_back(ln);
      continue;
    }
    if (t[0] == '>') {
      size_t q = 0;
      while (q < t.size() && (t[q] == '>' || t[q] == ' ')) q++;
      size_t depth = 0;
      for (size_t k = 0; k < q; k++) depth += t[k] == '>';
      ln.kind = QUOTE;
      ln.level = (uint8_t)(depth > 3 ? 2 : depth - 1);
      inlineSpans(t.substr(q), ln.spans);
      if (ln.spans.empty()) continue;
      out.push_back(ln);
      continue;
    }
    if (t[0] == '|') {
      ln.kind = TABLE;
      std::string row = t.substr(1);
      if (!row.empty() && row.back() == '|') row.pop_back();
      size_t a = 0;
      bool first = true;
      while (a <= row.size()) {
        size_t b = row.find('|', a);
        std::string cell = trim(row.substr(a, b == std::string::npos ? std::string::npos : b - a));
        if (!first) addSpan(ln.spans, "  \xC2\xB7  ", MUTED);   // " · " between cells
        inlineSpans(cell, ln.spans);
        first = false;
        if (b == std::string::npos) break;
        a = b + 1;
      }
      out.push_back(ln);
      continue;
    }
    inlineSpans(t, ln.spans);
    out.push_back(ln);
  }
  while (!out.empty() && out.back().kind == BLANK) out.pop_back();
  return out;
}

// the text without markup, on one line: for the overview cards' preview
inline std::string plain(const std::string &src) {
  std::string r;
  for (const Line &l : parse(src)) {
    if (l.kind == RULE || l.kind == BLANK) continue;
    std::string t = l.marker.empty() ? "" : l.marker + " ";
    for (const Span &s : l.spans) t += s.text;
    t = trim(t);
    if (t.empty()) continue;
    if (!r.empty()) r += ' ';
    r += t;
  }
  return r;
}

}  // namespace md
