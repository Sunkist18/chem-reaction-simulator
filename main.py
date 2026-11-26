import streamlit as st
import base64
from html import escape
from pathlib import Path

FOLDER = Path(__file__).parent  # main.py가 있는 폴더
MAX_COUNT = 100  # 입력할 수 있는 최대 분자 수 = 물질마다 그리는 최대 그림 수


# ── 1. 반응 파일 읽기 ──────────────────────────────

def read_reactions():
    """reactions.txt를 읽어 [이름, 반응식, 종류, 설명] 목록을 만든다.
    파일이 없거나 쓸 반응이 없으면 기본 반응 2개를 쓴다. (예외 처리)"""
    default_reactions = [
        ["물 생성", "2H2 + O2 -> 2H2O", "합성", "수소와 산소가 반응하여 물이 만들어집니다."],
        ["암모니아 합성", "N2 + 3H2 -> 2NH3", "합성", "질소와 수소가 반응하여 암모니아가 만들어집니다."],
    ]
    try:
        file = open(FOLDER / "reactions.txt", "r", encoding="utf-8")
    except FileNotFoundError:
        st.warning("reactions.txt 파일이 없어 기본 반응 2개로 실행합니다.")
        return default_reactions

    reactions = []
    line_number = 0
    for line in file:
        line_number += 1  # 빈 줄도 세야 실제 줄 번호와 맞는다.
        line = line.strip()
        if line == "":
            continue  # 빈 줄은 건너뛴다.
        reaction = line.split(",")
        if len(reaction) != 4:
            st.warning(f"{line_number}번째 줄을 건너뛰었습니다: 항목은 4개여야 합니다.")
        elif "->" not in reaction[1]:
            st.warning(f"{line_number}번째 줄을 건너뛰었습니다: 반응식에 ->가 필요합니다")
        else:
            reactions.append(reaction)
    file.close()

    if len(reactions) == 0:
        st.warning("사용 가능한 반응이 없어 기본 반응 2개로 실행합니다.")
        return default_reactions
    return reactions


# ── 2. 반응식 쪼개기 ───────────────────────────────

def parse_reaction(equation):
    """반응식을 ->와 +로 쪼개 [반응물 목록, 생성물 목록]을 만든다. 물질 하나는 [화학식, 계수].
    '2H2 + O2 -> 2H2O' → [[['H2', 2], ['O2', 1]], [['H2O', 2]]]"""
    result = []
    for side in equation.split("->"):  # 화살표 왼쪽은 반응물, 오른쪽은 생성물
        substances = []
        for text in side.split("+"):  # + 로 나눠 물질 하나씩
            text = text.strip()
            position = 0
            while position < len(text) and text[position].isdigit():
                position += 1  # 맨 앞 숫자(계수)가 어디까지인지 찾는다.
            if position == 0:
                coefficient = 1  # 앞에 숫자가 없으면 계수는 1
            else:
                coefficient = int(text[:position])
            substances.append([text[position:], coefficient])  # 숫자 뒤가 화학식
        result.append(substances)
    return result


# ── 3. 계산 ────────────────────────────────────────

def calculate(reactants, products, counts):
    """반응 횟수(steps)와, 반응 전 개수(before)·1번당 변화량(changes) 목록을 구한다."""
    possible = []
    for i in range(len(reactants)):
        possible.append(counts[i] // reactants[i][1])  # 이 반응물로 반응할 수 있는 횟수
    steps = min(possible)  # 가장 적은 횟수에서 멈춘다. (한계 반응물)

    before = counts.copy()
    changes = []
    for formula, coefficient in reactants:
        changes.append(-coefficient)  # 반응물은 1번에 계수만큼 줄고
    for formula, coefficient in products:
        before.append(0)
        changes.append(coefficient)  # 생성물은 0개에서 1번에 계수만큼 는다.
    return steps, before, changes


def counts_at_step(before, changes, step):
    counts = []
    for i in range(len(before)):
        count = before[i] + changes[i] * step
        counts.append(count)
    return counts


# ── 4. 화면에 보여주기 ─────────────────────────────

def display_formula(formula):
    # 화면에서만 H2O를 H₂O처럼 표시합니다.
    digits = "0123456789"
    subscripts = "₀₁₂₃₄₅₆₇₈₉"
    result = ""
    for letter in formula:
        if letter in digits:
            result += subscripts[int(letter)]
        else:
            result += letter
    return result


def show_equation(reaction, reactants, products):
    """맨 위의 큰 반응식과 종류·설명 한 줄을 보여준다. (계수 1은 안 쓴다)"""
    sides = []
    for side in [reactants, products]:
        terms = []
        for formula, coefficient in side:
            if coefficient == 1:
                terms.append(display_formula(formula))
            else:
                terms.append(str(coefficient) + display_formula(formula))
        sides.append(" + ".join(terms))
    st.html('<h2 class="reaction-equation">' + escape(" → ".join(sides)) + "</h2>")
    st.caption(reaction[2] + " · " + reaction[3])


def show_result(reactants, products, final):
    amounts = []
    for i in range(len(products)):
        formula = products[i][0]
        # 최종 개수 목록에는 반응물 다음에 생성물이 들어 있습니다.
        count = final[len(reactants) + i]
        amounts.append(f"{formula} {count}개")
    st.html('<h2 class="reaction-result">최대 생성량 · ' + escape(", ".join(amounts)) + '</h2>')
    remaining = []
    for i in range(len(reactants)):
        formula = reactants[i][0]
        remaining.append(f"{formula} {final[i]}개")
    st.write("남은 반응물 · " + ", ".join(remaining))


def show_molecules(substances, before, after):
    """반응 전/후 분자 모형 그림을 보여준다. 그림 1개 = 분자 1개 (물질마다 최대 100개)"""
    panel = '<div class="molecule-comparison"><h3>반응 전</h3><h3>반응 후</h3>'
    for i in range(len(substances)):
        formula = substances[i][0]
        svg = (FOLDER / "molecules" / (formula + ".svg")).read_bytes()  # 그림 파일을 읽는다.
        data = base64.b64encode(svg).decode()  # 그림을 글자(base64)로 바꾼다.
        icon = f'<img src="data:image/svg+xml;base64,{data}" alt="">'  # 글자를 <img> 태그에 넣는다.
        for count in [before[i], after[i]]:
            panel += f'<div class="species"><b>{escape(formula)} · {count}개</b>'
            panel += '<div class="particles">' + icon * min(count, MAX_COUNT) + "</div></div>"
    st.html(panel + "</div>")
    if max(before + after) > MAX_COUNT:
        st.caption(f"그림은 물질마다 {MAX_COUNT}개까지만 표시합니다. 정확한 수는 표를 보세요.")


def show_change_table(substances, before, after):
    """'반응 전 / 변화량 / 반응 후' 표를 마크다운 글자로 만들어 보여준다."""
    header = "| 분자 수(개) |"
    divider = "| --- |"
    row_before = "| 반응 전 |"
    row_change = "| 변화량 |"
    row_after = "| **반응 후** |"
    for i in range(len(substances)):
        difference = after[i] - before[i]
        sign = ""
        if difference > 0:
            sign = "+"  # 늘어난 물질은 +를 붙인다.
        header += f" {display_formula(substances[i][0])} |"
        divider += " ---: |"
        row_before += f" {before[i]} |"
        row_change += f" {sign}{difference} |"
        row_after += f" **{after[i]}** |"
    st.subheader("반응 전후 분자 수")
    with st.container(key="reaction-summary"):  # style.css가 이 이름으로 표를 꾸민다.
        st.markdown("\n".join([header, divider, row_before, row_change, row_after]))


def show_history_table(substances, before, changes, steps):
    """'단계별 수치 보기' 안에 0단계부터 마지막 단계까지 개수를 표로 보여준다."""
    table = "| 단계 |"
    for substance in substances:
        table += substance[0] + "|"
    table += "\n" + "| --- " * (1 + len(substances)) + "|\n"
    for step in range(steps + 1):
        table += f"| {step} |"
        for count in counts_at_step(before, changes, step):
            table += f" {count} |"
        table += "\n"
    with st.expander("단계별 수치 보기"):
        st.markdown(table)


# ── 5. 전체 흐름 (목차) ────────────────────────────

def show_screen():
    """화면에 나오는 순서대로 위 함수들을 부른다."""
    # 1) 화면 준비: 탭 이름, 디자인(style.css), 제목
    st.set_page_config(page_title="화학 반응 시뮬레이터", layout="centered")
    st.html("<style>" + (FOLDER / "style.css").read_text(encoding="utf-8") + "</style>")
    st.title("화학 반응 시뮬레이터")

    # 2) 반응 고르기: 이름 목록으로 메뉴를 만들고, 고른 반응식을 쪼갠다.
    reactions = read_reactions()
    names = []
    for reaction in reactions:
        names.append(reaction[0])
    name = st.selectbox("반응 선택", names)
    reaction = reactions[names.index(name)]  # 고른 이름이 몇 번째인지 찾아 그 반응을 꺼낸다.
    reactants, products = parse_reaction(reaction[1])
    show_equation(reaction, reactants, products)

    # 3) 개수 입력: 반응물마다 입력칸을 2열로 만든다.
    counts = []
    columns = st.columns(2)
    for i in range(len(reactants)):
        label = reactants[i][0] + " 분자 수"
        counts.append(columns[i % 2].number_input(label, min_value=0, max_value=MAX_COUNT))

    # 4) 계산
    steps, before, changes = calculate(reactants, products, counts)
    after = counts_at_step(before, changes, steps)

    # 5) 결과 보여주기
    substances = reactants + products
    show_result(reactants, products, after)
    show_molecules(substances, before, after)
    show_change_table(substances, before, after)
    show_history_table(substances, before, changes, steps)


show_screen()
