#!/usr/bin/env python3
"""kunten2ocx のテスト。

    python3 test_kunten2ocx.py [スキーマのディレクトリ]

スキーマのディレクトリ（ocx-standard.xsd と ocx-standard.sch がある場所）を渡すと、
出力を OCX Standard v0.7 のスキーマでも検証する（lxml が必要）。
"""
import re
import sys
import unittest

from kunten2ocx import convert, MARK_NAME, TATE

D = lambda **k: '<ocx:del%s/>' % ''.join(' %s="%s"' % (a, k[a]) for a in ('henID', 'orig', 'mark') if a in k)
I = lambda t, **k: '<ocx:ins%s>%s</ocx:ins>' % (''.join(' %s="%s"' % (a, k[a]) for a in ('henID', 'mark') if a in k), t)

CASES = [
    # (説明, 入力, 期待する出力, 解析用テキスト)
    ('レ点＋読みの指定', '不㆑猒(ズ)',
     D(henID='h1', orig='不', mark='レ') + '猒' + I('ズ', henID='h1'), '猒ズ'),
    ('レ点＋一二点', '不㆑知㆓其人㆒',
     D(henID='h1', orig='不', mark='レ') + D(henID='h2', orig='知', mark='二') + '其人'
     + I('知', henID='h2', mark='一') + I('不', henID='h1'), '其人知不'),
    ('読みを送り仮名の前に置く', '可㆑死(ベ)シ',
     D(henID='h1', orig='可', mark='レ') + '死' + I('ベ', henID='h1') + 'シ', '死ベシ'),
    ('今昔物語集の例', '「我垢穢ヲ不㆑猒(ズ)」ト云テ',
     '「我垢穢ヲ' + D(henID='h1', orig='不', mark='レ') + '猒' + I('ズ', henID='h1') + '」ト云テ',
     '「我垢穢ヲ猒ズ」ト云テ'),
    ('レ点の連続', '不㆑可㆑不㆑知',
     D(henID='h1', orig='不', mark='レ') + D(henID='h2', orig='可', mark='レ') + D(henID='h3', orig='不', mark='レ')
     + '知' + I('不', henID='h3') + I('可', henID='h2') + I('不', henID='h1'), '知不可不'),
    ('レ点の連続に読みを順に指定', '不㆑可㆑知(ベカラ)(ズ)',
     D(henID='h1', orig='不', mark='レ') + D(henID='h2', orig='可', mark='レ') + '知'
     + I('ベカラ', henID='h2') + I('ズ', henID='h1'), '知ベカラズ'),
    ('読みを返って読む字の後ろに書く', '不㆑知(ズ)㆓其人㆒',
     D(henID='h1', orig='不', mark='レ') + D(henID='h2', orig='知', mark='二') + '其人'
     + I('知', henID='h2', mark='一') + I('ズ', henID='h1'), '其人知ズ'),
    ('読みと送り仮名と返読の順', '不㆑可㆑死(ベ)シ',
     D(henID='h1', orig='不', mark='レ') + D(henID='h2', orig='可', mark='レ') + '死'
     + I('ベ', henID='h2') + 'シ' + I('不', henID='h1'), '死ベシ不'),
    ('上下点と一二点の入れ子', '有㆘能為㆓狗盗㆒者㆖',
     D(henID='h1', orig='有', mark='下') + '能' + D(henID='h2', orig='為', mark='二') + '狗盗'
     + I('為', henID='h2', mark='一') + '者' + I('有', henID='h1', mark='上'), '能狗盗為者有'),
    ('一二三点', '欲㆔得㆓其人㆒',
     D(henID='h1', orig='欲', mark='三') + D(henID='h2', orig='得', mark='二') + '其人'
     + I('得', henID='h2', mark='一') + I('欲', henID='h1'), '其人得欲'),
    ('一レ点', '甲㆓乙㆒㆑丙',
     D(henID='h1', orig='甲', mark='二') + D(henID='h2', orig='乙', mark='一レ') + '丙'
     + I('乙', henID='h2') + I('甲', henID='h1'), '丙乙甲'),
    ('送り仮名付きの返読', '不㆑知ラ㆓其ノ人ヲ㆒',
     D(henID='h1', orig='不', mark='レ') + D(henID='h2', orig='知ラ', mark='二') + '其ノ人ヲ'
     + I('知ラ', henID='h2', mark='一') + I('不', henID='h1'), '其ノ人ヲ知ラ不'),
    ('返り点を送り仮名の前に書く', '知㆓ラ其ノ人ヲ㆒',
     D(henID='h1', orig='知ラ', mark='二') + '其ノ人ヲ' + I('知ラ', henID='h1', mark='一'), '其ノ人ヲ知ラ'),
    ('再読文字', '未ダ㆑知ラ(ズ)',
     '未ダ' + D(henID='h1', orig='', mark='レ') + '知ラ' + I('ズ', henID='h1'), '未ダ知ラズ'),
    ('再読文字（読みの指定なし）', '未㆑知',
     '未' + D(henID='h1', orig='', mark='レ') + '知' + I('ズ', henID='h1'), '未知ズ'),
    ('補読', '使㆓人(ヲシテ)往㆒',
     D(henID='h1', orig='使', mark='二') + '人' + I('ヲシテ') + '往' + I('使', henID='h1', mark='一'),
     '人ヲシテ往使'),
    ('置き字', '学[而]時習㆑之',
     '学' + D(orig='而') + '時' + D(henID='h1', orig='習', mark='レ') + '之' + I('習', henID='h1'),
     '学時之習'),
    ('竪点', '所㆐以㆑然',
     D(henID='h1', orig='所以', mark='レ') + '然' + I('所以', henID='h1'), '然所以'),
    ('全角の括弧', '不㆑猒（ズ）［而］',
     D(henID='h1', orig='不', mark='レ') + '猒' + I('ズ', henID='h1') + D(orig='而'), '猒ズ'),
    ('返り点のない文', '子曰、學而時習之。', '子曰、學而時習之。', '子曰、學而時習之。'),
    ('XML の特殊文字', '不㆑知(<&>)',
     D(henID='h1', orig='不', mark='レ') + '知' + I('&lt;&amp;&gt;', henID='h1'), '知<&>'),
]

OPTION_CASES = [
    ('mark を記録しない', '不㆑猒(ズ)', dict(with_mark=False),
     '<ocx:del henID="h1" orig="不"/>猒<ocx:ins henID="h1">ズ</ocx:ins>'),
    ('接頭辞なし', '不㆑猒(ズ)', dict(prefix=''),
     '<del henID="h1" orig="不" mark="レ"/>猒<ins henID="h1">ズ</ins>'),
    ('再読文字を判定しない', '未㆑知(ズ)', dict(use_saidoku=False),
     D(henID='h1', orig='未', mark='レ') + '知' + I('ズ', henID='h1')),
    ('henID の指定', '不㆑猒', dict(id_prefix='k', start=30),
     D(henID='k30', orig='不', mark='レ') + '猒' + I('不', henID='k30')),
    ('文境界', '不㆑知。「不㆑猒。」', dict(eos=True),
     D(henID='h1', orig='不', mark='レ') + '知' + I('不', henID='h1') + '。<ocx:eos/>「'
     + D(henID='h2', orig='不', mark='レ') + '猒' + I('不', henID='h2') + '。」<ocx:eos/>'),
]

WARN_CASES = [
    ('返る先のないレ点', '知不㆑', '知不'),
    ('対応のない一点', '知㆒其人', '知其人'),
    ('対応のない二点', '知㆓其人', '知其人'),
    ('漢字に付かない返り点', '㆑知', '知'),
    ('閉じていない括弧', '知(ズ', '知(ズ'),
]


def plain(xml):
    """解析用テキスト: タグを取り去る。"""
    return re.sub(r'<[^>]+>', '', xml).replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')


def restore(xml):
    """原文の復元: del を @orig に置き換え、ins を取り除く。"""
    s = re.sub(r'<ocx:ins[^>]*>.*?</ocx:ins>', '', xml)
    s = re.sub(r'<ocx:del[^>]*? orig="([^"]*)"[^>]*/>', r'\1', s)
    return s.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')


def original(src):
    """入力から返り点・補った文字・括弧を取り除いた原文。"""
    s = re.sub(r'[(（][^)）]*[)）]', '', src)
    s = re.sub(r'[\[［\]］]', '', s)
    return ''.join(c for c in s if c not in MARK_NAME and c != TATE)


class Test(unittest.TestCase):
    def test_cases(self):
        for name, src, want, text in CASES:
            with self.subTest(name):
                got, _ = convert(src)
                self.assertEqual(got, want)
                self.assertEqual(plain(got), text)
                self.assertEqual(restore(got), original(src))

    def test_options(self):
        for name, src, opt, want in OPTION_CASES:
            with self.subTest(name):
                self.assertEqual(convert(src, **opt)[0], want)

    def test_warnings(self):
        for name, src, want in WARN_CASES:
            with self.subTest(name):
                msgs = []
                got, _ = convert(src, warn=msgs.append)
                self.assertEqual(got, want)
                self.assertTrue(msgs, '警告が出ていない')

    def test_no_warning_on_valid_input(self):
        for name, src, want, text in CASES:
            if name == '再読文字（読みの指定なし）':
                continue
            with self.subTest(name):
                msgs = []
                convert(src, warn=msgs.append)
                self.assertEqual(msgs, [])

    @unittest.skipUnless(len(sys.argv) > 1, 'スキーマのディレクトリが指定されていない')
    def test_schema(self):
        from lxml import etree, isoschematron
        d = SCHEMA_DIR.rstrip('/') + '/'
        xsd = etree.XMLSchema(etree.parse(d + 'ocx-standard.xsd'))
        sch = isoschematron.Schematron(etree.parse(d + 'ocx-standard.sch'), store_report=True)
        for name, src, want, text in CASES:
            with self.subTest(name):
                got, _ = convert(src)
                doc = ('<ocx:doc textID="t" corpusName="c" xmlns:ocx="https://openchj.github.io/ns/ocx">'
                       + got + '<ocx:eos/></ocx:doc>')
                t = etree.fromstring(doc.encode('utf-8')).getroottree()
                self.assertTrue(xsd.validate(t), xsd.error_log)
                ok = sch.validate(t)
                msgs = [x.text.strip() for x in
                        sch.validation_report.iter('{http://purl.oclc.org/dsdl/svrl}text')]
                self.assertTrue(ok, msgs)


if __name__ == '__main__':
    SCHEMA_DIR = sys.argv[1] if len(sys.argv) > 1 else None
    unittest.main(argv=sys.argv[:1])
