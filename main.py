import flet as ft
from typing import List, Optional
import ast
import operator as op
import re

# =====================================================================
# Theme & Design Tokens (Glassmorphism UI)
# =====================================================================
BG_GRADIENT    = ["#0f0c29", "#302b63", "#24243e"]
GLASS_PANEL    = "#10FFFFFF"  
GLASS_BTN_NUM  = "#08FFFFFF"  
GLASS_BTN_SPEC = "#15FFFFFF"  
GLASS_BORDER   = "#25FFFFFF"  

ACCENT_GLASS   = "#3300E5FF"  
ACCENT_BORDER  = "#6600E5FF"  
ACCENT_SOLID   = "#00E5FF"    

TEXT_PRIMARY   = "#FFFFFF"
TEXT_SECONDARY = "#A0A0B0"
TEXT_SPECIAL   = "#00E5FF"    

RADIUS_BTN     = 24           
RADIUS_PANEL   = 36
BTN_SIZE       = 74
BTN_SPACING    = 12


# =====================================================================
# Evaluation Engine (Pre-compiled AST)
# =====================================================================
_OPERATORS = {
    ast.Add:  op.add, ast.Sub:  op.sub, ast.Mult: op.mul,
    ast.Div:  op.truediv, ast.USub: op.neg, ast.UAdd: op.pos,
}

def _eval_node(node):
    """Recursively walks the AST to evaluate math expressions safely."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)): return node.value
        raise ValueError("Unsupported literal")
    elif isinstance(node, ast.BinOp):
        return _OPERATORS[type(node.op)](_eval_node(node.left), _eval_node(node.right))
    elif isinstance(node, ast.UnaryOp):
        return _OPERATORS[type(node.op)](_eval_node(node.operand))
    raise ValueError("Unsupported expression")

def _safe_eval(expression: str) -> float:
    """Parses a string into an AST tree to prevent dangerous eval() calls."""
    tree = ast.parse(expression, mode="eval")
    return _eval_node(tree.body)


# =====================================================================
# Main Application Lifecycle
# =====================================================================
def main(page: ft.Page):
    
    # --- Window Configuration ---
    page.title = "Glass Calc"
    page.padding = 0 
    page.theme = ft.Theme(font_family="Consolas") 

    # Enforce strict layout constraints
    try:
        page.window.width = 400
        page.window.height = 720
        page.window.resizable = False
    except AttributeError:
        page.window_width = 400
        page.window_height = 720
        page.window_resizable = False

    # --- Application State ---
    evaluated = False
    history_list: List[str] = [] 

    # --- UI: Display Layer ---
    equation_display = ft.Text(
        value=" ", # Pre-allocated space to prevent layout collapse
        color=TEXT_SECONDARY,
        size=22,
        weight=ft.FontWeight.W_400,
        text_align=ft.TextAlign.RIGHT,
        no_wrap=True,
        overflow=ft.TextOverflow.ELLIPSIS,
    )

    result_display = ft.Text(
        value="0",
        color=TEXT_PRIMARY,
        size=64,
        weight=ft.FontWeight.W_300,
        text_align=ft.TextAlign.RIGHT,
        no_wrap=True,
        overflow=ft.TextOverflow.ELLIPSIS,
    )

    def _fit_result_font(value: str):
        """Responsive scaling for character overflow."""
        new_size = 64
        if len(value) >= 12: new_size = 38
        elif len(value) >= 8: new_size = 50
        
        if result_display.size != new_size:
            result_display.size = new_size


    # --- UI: History Modal Layer ---
    history_content = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, height=300)

    # Pre-allocate dialog to minimize DOM insertion overhead
    history_dialog = ft.AlertDialog(
        modal=True,
        title=ft.Row(
            controls=[
                ft.Image(src="history_icon.png", color=ACCENT_SOLID, width=24, height=24),
                ft.Text("  History", color=TEXT_PRIMARY, size=22, weight=ft.FontWeight.BOLD),
            ],
        ),
        content=history_content,
        bgcolor="#1E2235", 
        content_padding=ft.Padding(left=24, top=20, right=24, bottom=20),
        shape=ft.RoundedRectangleBorder(radius=24),
        actions=[
            ft.TextButton("Close", style=ft.ButtonStyle(color=ACCENT_SOLID), on_click=lambda _: close_history())
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def show_history(e):
        """Builds state-driven list elements and handles safe dialog rendering."""
        if not history_list:
            rows = [ft.Text("No history yet.", color=TEXT_SECONDARY, size=15)]
        else:
            rows = []
            for entry in history_list:
                parts = entry.split(" = ", 1)
                if len(parts) == 2:
                    rows.append(
                        ft.Row(
                            controls=[
                                ft.Text(parts[0], color=TEXT_SECONDARY, size=16, expand=True),
                                ft.Text("= " + parts[1], color=ACCENT_SOLID, size=18, weight=ft.FontWeight.BOLD),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        )
                    )
                else:
                    rows.append(ft.Text(entry, color=TEXT_PRIMARY, size=16))
        
        history_content.controls = rows
        
        # Flet 0.22+ safe opening route
        if hasattr(page, 'open'):
            page.open(history_dialog)
        else:
            if history_dialog not in page.overlay:
                page.overlay.append(history_dialog)
            history_dialog.open = True
            page.update()

    def close_history():
        if hasattr(page, 'close'): page.close(history_dialog)
        else:
            history_dialog.open = False
            page.update()

    history_btn = ft.Container(
        content=ft.Image(src="history_icon.png", color="white70", width=28, height=28), 
        width=48,
        height=48,
        alignment=ft.Alignment(0.0, 0.0), 
        bgcolor="transparent", 
        border_radius=24,
        ink=True,
        on_click=show_history,
        tooltip="View History",
    )

    display_panel = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row(controls=[history_btn], alignment=ft.MainAxisAlignment.START),
                ft.Container(expand=True), 
                equation_display,
                result_display,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.END,
            spacing=4, 
        ),
        padding=ft.Padding(left=24, top=24, right=28, bottom=24),
        expand=True,
    )


    # --- Logic: Event Controller ---
    def button_clicked(e):
        """Handles operator mapping, state mutation, and dispatching AST evaluation."""
        nonlocal evaluated
        data = e.control.data
        if not data: return

        current = result_display.value
        clean_current = current[:-1] if current and current[-1] in ("+", "-", "×", "÷") else current
        
        # Internal mapping for Python compatability
        math_expr = clean_current.replace("×", "*").replace("÷", "/")

        if data == "C":
            result_display.value = "0"
            equation_display.value = " " 
            evaluated = False

        elif data == "±":
            if current not in ("0", "Error"):
                try:
                    ans = _safe_eval(math_expr) * -1
                    if isinstance(ans, float) and ans.is_integer(): ans = int(ans)
                    result_display.value = str(ans)
                except Exception:
                    pass 

        elif data == "%":
            if current not in ("0", "Error"):
                try:
                    ans = _safe_eval(math_expr) / 100
                    if isinstance(ans, float) and ans.is_integer(): result_display.value = str(int(ans))
                    else: result_display.value = f"{ans:g}"
                except Exception:
                    result_display.value = "Error"

        elif data == "=":
            if evaluated: return
            try:
                answer = _safe_eval(math_expr)
                if isinstance(answer, float) and answer.is_integer(): answer = int(answer)
                    
                eq_str = clean_current
                ans_str = str(answer)

                # Append to stack, cap memory at 10 items
                history_list.insert(0, f"{eq_str} = {ans_str}")
                if len(history_list) > 10: history_list.pop()

                equation_display.value = eq_str 
                result_display.value = ans_str
                evaluated = True
            except ZeroDivisionError:
                result_display.value = "÷0 Error"
                equation_display.value = current
                evaluated = True
            except Exception:
                result_display.value = "Error"
                equation_display.value = current
                evaluated = True

        elif data in ("+", "-", "×", "÷"):
            if evaluated:
                equation_display.value = " "
                if current != "Error": result_display.value = current + data
                evaluated = False
            else:
                if current == "Error": return
                # Mutate trailing operator to avoid syntax crashes
                if current and current[-1] in ("+", "-", "×", "÷"):
                    result_display.value = current[:-1] + data
                else:
                    result_display.value = current + data

        elif data == ".":
            if evaluated:
                result_display.value = "0."
                equation_display.value = " "
                evaluated = False
            else:
                segments = re.split(r'[\+\-\×\÷]', current)
                last_seg = segments[-1]
                
                # Prevent multiple decimal injections per float segment
                if "." not in last_seg:
                    if not current or current[-1] in ("+", "-", "×", "÷"):
                        result_display.value = current + "0."
                    else:
                        result_display.value = current + "."

        else:
            if evaluated:
                equation_display.value = " "
                result_display.value = data
                evaluated = False
            else:
                if current in ("0", "Error"): result_display.value = data
                else: result_display.value = current + data

        _fit_result_font(result_display.value)
        page.update() 


    # --- UI: Factory Pattern ---
    def build_btn(
        label: str,
        data: Optional[str] = None, 
        bg: str = GLASS_BTN_NUM,
        fg: str = TEXT_PRIMARY,
        border_color: str = GLASS_BORDER,
        wide: bool = False,
    ) -> ft.Container:
        """Constructs and returns standardized interactive UI components."""
        if data is None: data = label

        _btn_border = ft.Border(
            top=ft.BorderSide(1, border_color),
            right=ft.BorderSide(1, border_color),
            bottom=ft.BorderSide(1, border_color),
            left=ft.BorderSide(1, border_color)
        )

        return ft.Container(
            data=data,
            content=ft.Text(label, size=24, color=fg, weight=ft.FontWeight.W_400, text_align=ft.TextAlign.CENTER),
            alignment=ft.Alignment(0.0, 0.0), 
            width=(BTN_SIZE * 2 + BTN_SPACING) if wide else BTN_SIZE,
            height=BTN_SIZE,
            bgcolor=bg,
            border_radius=RADIUS_BTN,
            ink=True,
            on_click=button_clicked,
            animate_scale=ft.Animation(100, ft.AnimationCurve.EASE_OUT),
            border=_btn_border if bg != ACCENT_SOLID else None,
            blur=5, 
        )


    # --- Master Layout Assembly ---
    ROW = ft.MainAxisAlignment.SPACE_BETWEEN

    keypad = ft.Container(
        content=ft.Column(
            controls=[
                ft.Row([
                    build_btn("C", bg=GLASS_BTN_SPEC, fg=TEXT_SPECIAL), 
                    build_btn("±", bg=GLASS_BTN_SPEC), 
                    build_btn("%", bg=GLASS_BTN_SPEC), 
                    build_btn("÷", bg=ACCENT_GLASS, fg=ACCENT_SOLID, border_color=ACCENT_BORDER)
                ], alignment=ROW),
                ft.Row([
                    build_btn("7"), build_btn("8"), build_btn("9"), 
                    build_btn("×", bg=ACCENT_GLASS, fg=ACCENT_SOLID, border_color=ACCENT_BORDER)
                ], alignment=ROW),
                ft.Row([
                    build_btn("4"), build_btn("5"), build_btn("6"), 
                    build_btn("-", bg=ACCENT_GLASS, fg=ACCENT_SOLID, border_color=ACCENT_BORDER)
                ], alignment=ROW),
                ft.Row([
                    build_btn("1"), build_btn("2"), build_btn("3"), 
                    build_btn("+", bg=ACCENT_GLASS, fg=ACCENT_SOLID, border_color=ACCENT_BORDER)
                ], alignment=ROW),
                ft.Row([
                    build_btn("0", wide=True), 
                    build_btn("."), 
                    build_btn("=", bg=ACCENT_SOLID, fg="#000000") 
                ], alignment=ROW),
            ],
            spacing=BTN_SPACING,
        ),
        padding=ft.Padding(left=20, top=24, right=20, bottom=32),
        bgcolor=GLASS_PANEL,
        border_radius=ft.BorderRadius(top_left=RADIUS_PANEL, top_right=RADIUS_PANEL, bottom_left=0, bottom_right=0), 
        border=ft.Border(top=ft.BorderSide(1, GLASS_BORDER), right=None, bottom=None, left=None),
        blur=25, 
    )

    # Responsive wrapper to prevent max-width skewing on desktop
    calc_body = ft.Container(
        width=400,
        height=720,
        content=ft.Column(controls=[display_panel, keypad], spacing=0, expand=True),
        shadow=ft.BoxShadow(spread_radius=0, blur_radius=50, color="#4D000000")
    )

    master_bg = ft.Container(
        expand=True,
        gradient=ft.LinearGradient(
            begin=ft.Alignment(-1.0, -1.0), 
            end=ft.Alignment(1.0, 1.0),     
            colors=BG_GRADIENT
        ),
        alignment=ft.Alignment(0.0, 0.0), 
        content=calc_body
    )

    page.add(master_bg)


if __name__ == "__main__":
    ft.app(target=main, assets_dir=".")