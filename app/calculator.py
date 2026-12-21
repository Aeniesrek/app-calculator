"""安全な四則演算エンジン。

eval() は任意コード実行の危険があるため使わず、ASTを解析して
許可した演算（+ - * / と括弧・単項マイナス）だけを計算する。

【かみくだいた説明】
Python には eval("1+2") のように「文字列をプログラムとして実行する」機能がある。
しかし悪意のある人が "__import__('os').system('...')" のような文字列を送ると、
サーバーの上で好き勝手なプログラムが動いてしまう（とても危険）。

そこでこのファイルでは、式をいったん「AST（抽象構文木）」という木の形に分解し、
木の部品を1つずつ確かめながら「数字・足す・引く・掛ける・割る」だけを計算する。
それ以外の部品（関数呼び出し・変数など）が出てきたら、計算せずにエラーにする。

例: "2+3*4" を分解した木（掛け算が先に計算されるので、下の方にある）
    (+)
     ├─ 2
     └─ (*)
         ├─ 3
         └─ 4
"""

from __future__ import annotations  # 型ヒントの評価を遅延する（PEP 563）

import ast  # 式を「木」に分解するための標準ライブラリ
import operator  # +, -, *, / を「関数」として扱うための標準ライブラリ
import re  # 文字のパターンを調べる（正規表現）ための標準ライブラリ
from decimal import Context, Decimal, DecimalException, localcontext

# Decimal ＝ 10進数で正確に計算する数の型。
#   普通の小数(float)だと 0.1 + 0.2 = 0.30000000000000004 と誤差が出るが、Decimal なら 0.3 になる。
# Context ＝ Decimal の計算ルール。prec ＝ 有効数字の桁数（28桁まで計算する）。
# この設定は calculate() の中で localcontext を使って毎回適用する。
#   （getcontext().prec = 28 のように書くと、そのスレッドにしか効かない。
#     Webサーバーは別のスレッドで計算するため、設定が効かなくなってしまう）
_CONTEXT = Context(prec=28)

# 式の最大文字数。ものすごく長い式を送りつけてサーバーを重くする攻撃を防ぐ。
MAX_EXPRESSION_LENGTH = 200

# 式に使ってよい文字：数字・小数点・+ - * /・括弧・空白・指数表記の e/E（例: 1e3 = 1000）。
# これ以外（16進数の 0x10、区切りの 1_000、文字など）は、木に分解する前にはじく。
_ALLOWED_CHARS = re.compile(r"[0-9.+\-*/()\seE]*")

# 許可する「2項演算」（左右に数がある演算）の一覧表。
#   左 = 木の部品の種類、右 = 実際に計算する関数
_BINARY_OPS = {
    ast.Add: operator.add,  # a + b
    ast.Sub: operator.sub,  # a - b
    ast.Mult: operator.mul,  # a * b
    ast.Div: operator.truediv,  # a / b
}
# 許可する「単項演算」（数が1つだけの演算）の一覧表。例: -5 の「-」
_UNARY_OPS = {
    ast.UAdd: operator.pos,  # +a
    ast.USub: operator.neg,  # -a
}
# ※ ここに載っていない演算（** べき乗、% 余り など）はすべてエラーになる。


class CalculationError(ValueError):
    """ユーザー入力が不正な場合に送出する。"""

    # このエラーが起きると、main.py が「400 Bad Request（入力が間違っています）」として
    # エラーメッセージをブラウザに返す。


def _eval_node(node: ast.AST) -> Decimal:
    # 木の部品（node）を1つ受け取り、その値を計算して返す関数。
    # 部品の中にさらに部品がある場合は、自分自身を呼び出して奥から順に計算する（これを「再帰」という）。

    # 木のいちばん上（入れ物）。中身（body）を計算する。
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    # 数字そのもの。True/False や複素数(1j)は通さないよう、int と float だけ許可する。
    # Decimal(str(...)) と一度文字列にするのは、float の誤差を持ち込まないため。
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return Decimal(str(node.value))
    # 2項演算（例: 3*4）。左と右をそれぞれ先に計算してから、一覧表の関数で計算する。
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        try:
            return _BINARY_OPS[type(node.op)](left, right)
        except ZeroDivisionError as exc:  # 1/0 や 0/0
            raise CalculationError("0で割ることはできません") from exc
        except DecimalException as exc:  # ∞-∞ など、答えが決まらない計算
            raise CalculationError("計算できない値です") from exc
    # 単項演算（例: -5）。中身を計算してから符号を付ける。
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    # ここまでのどれにも当てはまらない＝許可していない部品（関数呼び出し・変数・** など）。
    raise CalculationError("使用できない文字が含まれています")


def normalize(value: Decimal) -> str:
    """表示用に整形する（末尾の0や不要な小数点を削る）。"""
    # 無限大(∞)や「数ではない値」は表示できないのでエラーにする。例: 1e400（大きすぎる数）
    if not value.is_finite():
        raise CalculationError("計算できない値です")
    if value.is_zero():
        return "0"
    # normalize() で末尾の0を削る。例: 2.50 → 2.5、 4.0 → 4
    value = value.normalize()
    # 桁が大きすぎる・小さすぎる場合は指数表記のまま返す
    #   adjusted() ＝ 10の何乗の桁か。例: 12345 → 4、 0.001 → -3
    if abs(value.adjusted()) >= _CONTEXT.prec:
        return str(value)
    # それ以外は普通の小数表記（"f" ＝ fixed-point）で返す。例: 1E+2 → "100"
    return format(value, "f")


def calculate(expression: str) -> str:
    """式を計算し、結果を文字列で返す。"""
    # ① 前後の空白を消し、電卓ボタンの記号（× ÷）を Python の記号（* /）に置き換える。
    #   (expression or "") は、None が来ても空文字として扱うための書き方。
    expr = (expression or "").strip().replace("×", "*").replace("÷", "/")
    # ② 空っぽ・長すぎる式は、計算する前にはじく。
    if not expr:
        raise CalculationError("式が空です")
    if len(expr) > MAX_EXPRESSION_LENGTH:
        raise CalculationError(f"式は{MAX_EXPRESSION_LENGTH}文字以内にしてください")
    if not _ALLOWED_CHARS.fullmatch(expr):
        raise CalculationError("使用できない文字が含まれています")
    # ③ 式を木（AST）に分解する。文法として間違っていれば（例: "1+"）エラー。
    #   mode="eval" は「1つの式として読む」という指定（文や代入は受け付けない）。
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise CalculationError("式の形式が正しくありません") from exc
    # ④ 決めた計算ルール（28桁）の中で木を計算し、表示用に整えて返す。
    with localcontext(_CONTEXT):
        return normalize(_eval_node(tree))
