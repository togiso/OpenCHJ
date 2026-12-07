#!/usr/bin/env python3
"""kunten2ocx: 返り点付きの漢文を OCX Standard v0.7 の ocx:del / ocx:ins に変換する。

入力は原文の順序で書き、返り点を Unicode の漢文用記号（U+3191〜U+319F）で示す。
出力は読む順（訓読順）の本文で、原文との違いを ocx:del / ocx:ins に記録する。

    不㆑猒(ズ)        -> <ocx:del henID="h1" orig="不" mark="レ"/>猒<ocx:ins henID="h1">ズ</ocx:ins>
    不㆑知㆓其人㆒    -> <ocx:del .. orig="不" mark="レ"/><ocx:del .. orig="知" mark="二"/>其人<ocx:ins .. mark="一">知</ocx:ins><ocx:ins ..>不</ocx:ins>

入力記法の詳細は README.md を参照。
"""
import argparse
import sys
from xml.sax.saxutils import escape, quoteattr

# ---- 文字の分類 -----------------------------------------------------------

RE = '㆑'                      # ㆑
TATE = '㆐'                    # ㆐ 竪点（合符）
MARK_NAME = {
    '㆑': 'レ',
    '㆒': '一', '㆓': '二', '㆔': '三', '㆕': '四',
    '㆖': '上', '㆗': '中', '㆘': '下',
    '㆙': '甲', '㆚': '乙', '㆛': '丙', '㆜': '丁',
    '㆝': '天', '㆞': '地', '㆟': '人',
}
START = {'一', '上', '甲', '天'}            # 返読が始まる字に付く返り点
NEXT = {                                    # 次に読む字の返り点（近い順に探す）
    '一': ('二',), '二': ('三',), '三': ('四',),
    '上': ('中', '下'), '中': ('下',),
    '甲': ('乙',), '乙': ('丙',), '丙': ('丁',),
    '天': ('地',), '地': ('人',),
}
PAIR_OK = {('二', '一'), ('中', '上'), ('下', '上'), ('乙', '甲'), ('地', '天')}
DEL_MARKS = {'レ', '二', '三', '四', '中', '下', '乙', '丙', '丁', '地', '人',
             '一レ', '上レ', '甲レ', '天レ'}

# 再読文字と、二度目の読みの既定値（( ) で指定がない場合に使う）
SAIDOKU = {'未': 'ズ', '将': 'ス', '且': 'ス', '當': 'ベシ', '当': 'ベシ',
           '應': 'ベシ', '応': 'ベシ', '宜': 'ベシ', '須': 'ベシ',
           '猶': 'ゴトシ', '由': 'ゴトシ', '盍': 'ザル'}

OPEN_SUPP, CLOSE_SUPP = '(（', ')）'
OPEN_OKI, CLOSE_OKI = '[［', ']］'


def is_kana(c):
    return ('ぁ' <= c <= 'ゟ') or ('ァ' <= c <= 'ヺ') or c in 'ーヽヾ'


def is_kanji(c):
    o = ord(c)
    return (0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF
            or 0x20000 <= o <= 0x3FFFF or c in '々〻〇')


# ---- 字句解析 -------------------------------------------------------------

class Unit:
    """漢字 1 字（竪点でつないだ場合は複数字）と、それに付く送り仮名・返り点・( )。"""

    def __init__(self, base):
        self.base = base
        self.tail = []          # [('k', 送り仮名) | ('p', ( ) の中身)] を書かれた順に
        self.marks = []         # 返り点（名前に直したもの）
        self.children = []      # この字を読んだ直後に返って読む字
        self.emitted = False
        self.deferred = False   # 後から返って読む字か
        self.saidoku = False
        self.hen_id = None
        self.del_mark = None
        self.ins_mark = None

    @property
    def okuri(self):
        return ''.join(t for k, t in self.tail if k == 'k')

    @property
    def orig(self):
        return self.base + self.okuri


class Parser:
    def __init__(self, text, warn):
        self.s, self.i, self.warn = text, 0, warn
        self.tokens = []        # Unit | ('text', str) | ('okiji', str) | ('supp', str)

    def group(self, closers):
        """開き括弧の次から閉じ括弧までを読む。"""
        j = self.i + 1
        while j < len(self.s) and self.s[j] not in closers:
            if self.s[j] == '\n':
                break
            j += 1
        if j >= len(self.s) or self.s[j] not in closers:
            self.warn('括弧が閉じていません: %r' % self.s[self.i:self.i + 10])
            return None
        body = self.s[self.i + 1:j]
        self.i = j + 1
        return body

    def parse(self):
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if is_kanji(c):
                self.unit()
            elif c in OPEN_SUPP:
                body = self.group(CLOSE_SUPP)
                if body is None:
                    self.text(c)
                    self.i += 1
                elif body:
                    self.tokens.append(('supp', body))
            elif c in OPEN_OKI:
                body = self.group(CLOSE_OKI)
                if body is None:
                    self.text(c)
                    self.i += 1
                elif body:
                    self.tokens.append(('okiji', body))
            elif c in MARK_NAME or c == TATE:
                self.warn('返り点 %s が漢字に付いていません（無視します）' % c)
                self.i += 1
            else:
                self.text(c)
                self.i += 1
        return self.tokens

    def text(self, c):
        if self.tokens and isinstance(self.tokens[-1], tuple) and self.tokens[-1][0] == 'text':
            self.tokens[-1] = ('text', self.tokens[-1][1] + c)
        else:
            self.tokens.append(('text', c))

    def unit(self):
        s = self.s
        base = s[self.i]
        self.i += 1
        while self.i + 1 < len(s) and s[self.i] == TATE and is_kanji(s[self.i + 1]):
            base += s[self.i + 1]           # 竪点でつないだ熟語は一つの単位
            self.i += 2
        u = Unit(base)
        while self.i < len(s):
            c = s[self.i]
            if is_kana(c):
                j = self.i
                while j < len(s) and is_kana(s[j]):
                    j += 1
                u.tail.append(('k', s[self.i:j]))
                self.i = j
            elif c in MARK_NAME:
                u.marks.append(MARK_NAME[c])
                self.i += 1
            elif c in OPEN_SUPP:
                body = self.group(CLOSE_SUPP)
                if body is None:
                    break
                if body:
                    u.tail.append(('p', body))
            else:
                break
        self.tokens.append(u)


# ---- 読む順の決定 ---------------------------------------------------------

def classify(u, warn, use_saidoku):
    """返り点から、後で読む字かどうかと、記録する mark を決める。"""
    u.re = 'レ' in u.marks
    series = [m for m in u.marks if m != 'レ']
    if len(series) > 1:
        warn('「%s」に返り点が複数あります（%s）。最初のものを使います' % (u.base, ''.join(series)))
    u.series = series[0] if series else None
    u.start = u.series if u.series in START else None
    u.deferred = u.re or (u.series is not None and u.series not in START)
    if u.deferred:
        name = (u.series or '') + ('レ' if u.re else '')
        if name in DEL_MARKS:
            u.del_mark = name
        else:
            warn('「%s」の返り点 %s は mark の語彙にありません（mark を省きます）' % (u.base, name))
        u.saidoku = use_saidoku and u.base in SAIDOKU


def reading_order(units, warn):
    """units に children（直後に返って読む字）を設定する。"""

    def emit(i):
        u = units[i]
        u.emitted = True
        # レ点: 一つ前の字に返る
        if i > 0 and units[i - 1].re and not units[i - 1].emitted:
            u.children.append(units[i - 1])
            emit(i - 1)
        # 一二点など: 次の返り点の付いた字に返る
        if u.series in NEXT:
            for j in range(i - 1, -1, -1):
                t = units[j]
                if not t.emitted and t.series in NEXT[u.series]:
                    u.children.append(t)
                    if u.start and not u.re and (t.series, u.start) in PAIR_OK and t.del_mark == t.series:
                        t.ins_mark = u.start
                    emit(j)
                    break
            else:
                if u.start:
                    warn('「%s」の %s 点に対応する返り点が見つかりません' % (u.base, u.start))

    for i, u in enumerate(units):
        if not u.deferred:
            emit(i)
    for u in units:
        if not u.emitted:
            warn('「%s」の返り点（%s）の返る先が見つかりません。原文の位置のままにします'
                 % (u.base, ''.join(u.marks)))
            u.deferred = u.saidoku = False
            u.del_mark = None


# ---- 出力 -----------------------------------------------------------------

class Writer:
    def __init__(self, prefix, with_mark, id_prefix, start, warn):
        self.p = prefix
        self.with_mark = with_mark
        self.id_prefix, self.n = id_prefix, start
        self.warn = warn

    def new_id(self):
        v = '%s%d' % (self.id_prefix, self.n)
        self.n += 1
        return v

    def del_(self, orig, hen_id=None, mark=None):
        a = ''
        if hen_id:
            a += ' henID=%s' % quoteattr(hen_id)
        a += ' orig=%s' % quoteattr(orig)
        if mark and self.with_mark:
            a += ' mark=%s' % quoteattr(mark)
        return '<%sdel%s/>' % (self.p, a)

    def ins(self, text, hen_id=None, mark=None):
        a = ''
        if hen_id:
            a += ' henID=%s' % quoteattr(hen_id)
        if mark and self.with_mark:
            a += ' mark=%s' % quoteattr(mark)
        return '<%sins%s>%s</%sins>' % (self.p, a, escape(text), self.p)

    def ins_unit(self, c, text):
        """返って読む字 c を、読む位置に書く。"""
        if text is None:
            if c.saidoku:
                text = SAIDOKU[c.base]
                self.warn('再読文字「%s」の二度目の読みが ( ) で指定されていません。既定の「%s」を使います'
                          % (c.base, text))
            else:
                text = c.orig
        return self.ins(text, c.hen_id, c.ins_mark)

    def unit(self, u):
        if u.deferred:                       # 原文での位置
            if u.saidoku:
                return escape(u.orig) + self.del_('', u.hen_id, u.del_mark)
            return self.del_(u.orig, u.hen_id, u.del_mark)

        # u を読んだあとに返って読む字を、読む順に並べる
        def flatten(x):
            r = []
            for c in x.children:
                r.append(c)
                r.extend(flatten(c))
            return r

        landing = flatten(u)
        text, extra = {}, {}                 # ( ) で指定された読み / 補読

        def assign(cands, t, owner):
            for x in cands:
                if id(x) not in text:
                    text[id(x)] = t
                    return x
            extra.setdefault(id(owner), []).append(t)
            return None

        # ( ) は、書かれた位置より後に読む字へ、読む順に割り当てる
        slots = [(k, t, assign(landing, t, u) if k == 'p' else None) for k, t in u.tail]
        for d in landing:
            for k, t in d.tail:
                if k == 'p':
                    assign(flatten(d), t, d)

        def put(x):
            return self.ins_unit(x, text.get(id(x))) + ''.join(self.ins(t) for t in extra.get(id(x), []))

        out, n = escape(u.base), 0
        for kind, t, target in slots:
            if kind == 'k':
                out += escape(t)
            elif target is not None:         # 読みを指定された字までを、この位置に書く
                m = next(i for i, x in enumerate(landing) if x is target)
                out += ''.join(put(x) for x in landing[n:m + 1])
                n = m + 1
            else:
                out += self.ins(t)           # 補読
        return out + ''.join(put(x) for x in landing[n:])


def convert(text, prefix='ocx:', with_mark=True, use_saidoku=True, id_prefix='h', start=1,
            eos=False, warn=None):
    """返り点付きの漢文 text を OCX の断片（文字列）に変換する。"""
    warn = warn or (lambda m: None)
    tokens = Parser(text, warn).parse()
    units = [t for t in tokens if isinstance(t, Unit)]
    for u in units:
        classify(u, warn, use_saidoku)
    reading_order(units, warn)
    w = Writer(prefix, with_mark, id_prefix, start, warn)
    for u in units:
        if u.deferred:
            u.hen_id = w.new_id()
    out = []
    for t in tokens:
        if isinstance(t, Unit):
            out.append(w.unit(t))
        elif t[0] == 'okiji':
            out.append(w.del_(t[1]))
        elif t[0] == 'supp':
            out.append(w.ins(t[1]))
        else:
            out.append(escape(t[1]))
    result = ''.join(out)
    if eos:
        result = add_eos(result, prefix)
    return result, w.n


def add_eos(s, prefix):
    """「。」（直後の閉じ括弧を含む）のあとに文境界を入れる。"""
    tag = '<%seos/>' % prefix
    out, i = '', 0
    while i < len(s):
        out += s[i]
        if s[i] == '。':
            j = i + 1
            while j < len(s) and s[j] in '」』）':
                out += s[j]
                j += 1
            out += tag
            i = j
            continue
        i += 1
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='返り点付きの漢文を OCX Standard v0.7 の ocx:del / ocx:ins に変換します。')
    ap.add_argument('file', nargs='?', help='入力ファイル（UTF-8）。省略すると標準入力')
    ap.add_argument('-o', '--output', help='出力ファイル。省略すると標準出力')
    ap.add_argument('--no-mark', action='store_true', help='返り点を mark 属性に記録しない')
    ap.add_argument('--no-saidoku', action='store_true', help='再読文字を自動で判定しない（通常の返読として扱う）')
    ap.add_argument('--no-prefix', action='store_true', help='接頭辞 ocx: を付けない')
    ap.add_argument('--eos', action='store_true', help='「。」のあとに eos（文境界）を入れる')
    ap.add_argument('--doc', nargs=2, metavar=('TEXTID', 'CORPUSNAME'),
                    help='出力全体を doc 要素で囲む（--eos を含む。行末にも eos を入れる）')
    ap.add_argument('--id-prefix', default='h', help='henID の接頭辞（既定: h）')
    ap.add_argument('--id-start', type=int, default=1, help='henID の開始番号（既定: 1）')
    a = ap.parse_args(argv)

    text = open(a.file, encoding='utf-8').read() if a.file else sys.stdin.read()
    prefix = '' if a.no_prefix else 'ocx:'
    lineno = [0]

    def warn(m):
        print('警告（%d 行目）: %s' % (lineno[0], m), file=sys.stderr)

    n, lines = a.id_start, []
    for lineno[0], line in enumerate(text.split('\n'), 1):
        res, n = convert(line, prefix, not a.no_mark, not a.no_saidoku, a.id_prefix, n,
                         eos=a.eos or bool(a.doc), warn=warn)
        if a.doc and res.strip() and not res.rstrip().endswith('<%seos/>' % prefix):
            res += '<%seos/>' % prefix
        lines.append(res)
    result = '\n'.join(lines)
    if a.doc:
        ns = ('xmlns="https://openchj.github.io/ns/ocx"' if a.no_prefix
              else 'xmlns:ocx="https://openchj.github.io/ns/ocx"')
        result = '<%sdoc textID=%s corpusName=%s version="0.7" %s>\n%s\n</%sdoc>\n' % (
            prefix, quoteattr(a.doc[0]), quoteattr(a.doc[1]), ns, result.rstrip('\n'), prefix)
    if a.output:
        open(a.output, 'w', encoding='utf-8').write(result)
    else:
        sys.stdout.write(result)


if __name__ == '__main__':
    main()
