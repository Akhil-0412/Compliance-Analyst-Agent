"""
The analysis graph.

    guardrail ─┬─ blocked ─────────────────────────────────────────────▶ END
               ├─ general ─▶ chat ─────────────────────────────────────▶ END
               └─ analysis ─▶ retrieve ─▶ assess ─┬─▶ ask_user ⏸ ─▶ retrieve (with answers)
                                                  └─▶ analyze ─▶ validate ─┬─▶ govern ─▶ END
                                                        ▲                  ├─▶ expand ─┐
                                                        └──────────────────┴───────────┘
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agent import nodes
from app.agent.state import AnalysisState


def build_graph(checkpointer=None):
    g = StateGraph(AnalysisState)
    g.add_node("guardrail", nodes.guardrail)
    g.add_node("chat", nodes.chat)
    g.add_node("retrieve", nodes.retrieve_sources)
    g.add_node("assess", nodes.assess)
    g.add_node("ask_user", nodes.ask_user)
    g.add_node("analyze", nodes.analyze)
    g.add_node("validate", nodes.check)
    g.add_node("expand", nodes.look_up)
    g.add_node("govern", nodes.govern)

    g.add_edge(START, "guardrail")
    g.add_conditional_edges("guardrail", nodes.after_guardrail, {"end": END, "chat": "chat", "retrieve": "retrieve"})
    g.add_edge("chat", END)
    g.add_edge("retrieve", "assess")
    g.add_conditional_edges("assess", nodes.after_assess, {"ask_user": "ask_user", "analyze": "analyze"})
    g.add_edge("ask_user", "retrieve")
    g.add_conditional_edges("analyze", nodes.after_analyze, {"end": END, "validate": "validate"})
    g.add_conditional_edges("validate", nodes.after_validate, {"govern": "govern", "expand": "expand", "analyze": "analyze"})
    g.add_edge("expand", "analyze")
    g.add_edge("govern", END)
    return g.compile(checkpointer=checkpointer)
