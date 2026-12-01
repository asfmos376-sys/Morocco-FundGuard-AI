"""Visual tokens used by the unprotected Streamlit workspaces."""
import streamlit as st

from src.branding import french_ui, translate as localized

BACKGROUND = "#080F1C"
SURFACE = "#111D2E"
EMERALD = "#00D9A5"
CYAN = "#38BDF8"
GOLD = "#D4AF37"
CRITICAL = "#F43F5E"
WARNING = "#F59E0B"
TEXT = "#F1F5F9"
MUTED = "#94A3B8"
BORDER = "#243348"
FONT = "Inter, Segoe UI, system-ui, sans-serif"

# The marker is present only on unprotected routes. Rules cannot match the
# protected view, even if a browser retains a stale style node during rerun.
_STYLE = """
<style>
#fg-unprotected-theme {display:none;}
.stApp:has(#fg-unprotected-theme) {
  --fg-bg:#080F1C; --fg-surface:#111D2E; --fg-accent:#00D9A5;
  --fg-ai:#38BDF8; --fg-text:#F1F5F9; --fg-muted:#94A3B8; --fg-border:#243348;
  background:var(--fg-bg); color:var(--fg-text); color-scheme:dark;
}
.stApp:has(#fg-unprotected-theme) :is([data-testid="stMain"],[data-testid="stSidebar"],header[data-testid="stHeader"]) {
  color:var(--fg-text); font-family:Inter,"Segoe UI",system-ui,sans-serif;
}
.stApp:has(#fg-unprotected-theme) [data-testid="stMain"] {
  background:radial-gradient(ellipse at 92% 0%,rgba(56,189,248,.08),transparent 45%),var(--fg-bg);
}
.stApp:has(#fg-unprotected-theme) [data-testid="stMainBlockContainer"] {
  padding-top:4.6rem; padding-bottom:3rem;
}
.stApp:has(#fg-unprotected-theme) header[data-testid="stHeader"] {background:var(--fg-bg);}
.stApp:has(#fg-unprotected-theme) [data-testid="stAppDeployButton"] {display:none;}
.stApp:has(#fg-unprotected-theme) [data-testid="stSidebar"] {
  background:var(--fg-surface); border-right:1px solid var(--fg-border);
}
.stApp:has(#fg-unprotected-theme) :is(
  [data-testid="stMarkdownContainer"],[data-testid="stHeading"],[data-testid="stWidgetLabel"],
  [data-testid="stRadio"],[data-testid="stMetric"],[data-testid="stText"],[data-testid="stAlert"],
  [data-testid="stHeaderActionElements"],[data-testid="stToolbar"],summary
) {color:var(--fg-text);}
.stApp:has(#fg-unprotected-theme) [data-testid="stCaptionContainer"],
.stApp:has(#fg-unprotected-theme) [data-testid="stCaptionContainer"] p {
  color:var(--fg-muted)!important;opacity:1;
}
.stApp:has(#fg-unprotected-theme) :is([data-testid="stExpander"],[data-testid="stVerticalBlockBorderWrapper"]) {
  border-color:var(--fg-border);
}
.stApp:has(#fg-unprotected-theme) [data-testid="stExpander"] details,
.stApp:has(#fg-unprotected-theme) [data-testid="stExpander"] summary {
  background:var(--fg-surface);border-color:var(--fg-border);color:var(--fg-text);
}
.stApp:has(#fg-unprotected-theme) [data-testid="stExpander"] summary:hover {background:#162B39;}
.stApp:has(#fg-unprotected-theme) [data-testid="stText"] * {
  color:var(--fg-text)!important;white-space:pre-wrap;overflow-wrap:anywhere;
}
.stApp:has(#fg-unprotected-theme) :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-tertiary"],
  [data-testid="stBaseButton-primary"],[data-testid="stBaseButton-secondaryFormSubmit"],
  [data-testid="stBaseButton-primaryFormSubmit"]) {
  border:1px solid var(--fg-border); background-color:var(--fg-surface); color:var(--fg-text);
  transition:background-color .14s ease,border-color .14s ease; min-height:2.7rem;
}
.stApp:has(#fg-unprotected-theme) :is([data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"]) {
  border-color:var(--fg-accent); color:var(--fg-accent);
}
.stApp:has(#fg-unprotected-theme) :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-tertiary"],
  [data-testid="stBaseButton-primary"],[data-testid="stBaseButton-secondaryFormSubmit"],
  [data-testid="stBaseButton-primaryFormSubmit"]):hover:not(:disabled) {
  border-color:var(--fg-accent);background-color:#162B39;
}
.stApp:has(#fg-unprotected-theme) :is(button,input,textarea,[role="combobox"],summary):focus-visible {
  outline:2px solid var(--fg-ai);outline-offset:2px;
}
.stApp:has(#fg-unprotected-theme) :is([data-baseweb="select"]>div,[data-baseweb="input"],[data-baseweb="textarea"],
  [data-testid="stChatInput"]>div,[role="listbox"],[role="option"],input,textarea) {
  background-color:var(--fg-surface);color:var(--fg-text);border-color:var(--fg-border);
}
.stApp:has(#fg-unprotected-theme) :is(input,textarea)::placeholder {
  color:var(--fg-muted)!important;opacity:1;
}
.stApp:has(#fg-unprotected-theme) :is([data-baseweb="select"]>div,[role="option"]) :is(span,svg) {
  color:var(--fg-text);
}
.stApp:has(#fg-unprotected-theme) :is([data-testid="stAlert"],[data-testid="stAlert"] p) {color:var(--fg-text);}
.stApp:has(#fg-unprotected-theme) [data-testid="stAlert"] {background:#172639;}
.stApp:has(#fg-unprotected-theme) [data-testid="stMetricValue"] {
  font-variant-numeric:tabular-nums;font-size:clamp(1.1rem,2.5vw,1.65rem);
}
.stApp:has(#fg-unprotected-theme) .st-key-copilot_workspace [data-testid="stChatMessage"] {
  border:1px solid var(--fg-border);background:var(--fg-surface);color:var(--fg-text);
  border-left:2px solid var(--fg-ai);border-radius:.8rem;
}
.stApp:has(#fg-unprotected-theme) .st-key-copilot_workspace [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  border-left-color:var(--fg-accent);
}
.stApp:has(#fg-unprotected-theme) .st-key-copilot_workspace,
.stApp:has(#fg-unprotected-theme) .st-key-risk_workspace {
  border:1px solid var(--fg-border);padding:clamp(.8rem,2vw,1.35rem);border-radius:1rem;
  background:linear-gradient(145deg,rgba(56,189,248,.05),transparent 35%),var(--fg-bg);
}
.stApp:has(#fg-unprotected-theme) .st-key-risk_workspace [data-testid="stMetric"] {
  padding:1rem;background:var(--fg-surface);border:1px solid var(--fg-border);border-radius:.7rem;
}
@media(max-width:640px) {
  .stApp:has(#fg-unprotected-theme) [data-testid="stMainBlockContainer"] {padding-top:3.8rem;}
}
@media(prefers-reduced-motion:reduce) {
  .stApp:has(#fg-unprotected-theme) button {transition:none;}
}
</style>
<div id="fg-unprotected-theme" aria-hidden="true"></div>
"""


def apply_workspace_theme():
    st.html(_STYLE)


def style_financial_chart(figure):
    figure.update_layout(
        separators=", " if french_ui() else ".,",
        paper_bgcolor=BACKGROUND, plot_bgcolor=BACKGROUND, font={"family": FONT, "color": TEXT},
        hoverlabel={"bgcolor": SURFACE, "font_color": TEXT, "bordercolor": BORDER},
    )
    figure.update_xaxes(gridcolor=BORDER, zerolinecolor=BORDER, tickfont_color=MUTED)
    if french_ui():
        figure.update_xaxes(tickformat="%d/%m/%Y", selector={"type": "date"})
    figure.update_yaxes(gridcolor=BORDER, zerolinecolor=BORDER, tickfont_color=MUTED)
    return figure
