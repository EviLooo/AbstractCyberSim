"""Construction and public identity of interchangeable hierarchy controllers."""
HIERARCHIES = {
    "action_v1": {"label": "Original · exact actions", "version": "1.1"},
    "objectives_v2": {"label": "Ours · verified goals", "version": "2.1"},
    "pr4_v2": {"label": "Yazeed / PR #4 · flexible goals", "version": "pr4-adapted-1.0"},
}


def create_hierarchy(config, actors):
    if config.team.architecture != "hierarchy" or config.team.hierarchy_mode == "action_v1":
        return None
    if config.team.hierarchy_mode == "objectives_v2":
        from backend.app.objectives import ObjectiveHierarchy
        return ObjectiveHierarchy(config.team.coordinator_review_ticks)
    if config.team.hierarchy_mode == "pr4_v2":
        from backend.app.pr4_adapter import PR4Hierarchy
        return PR4Hierarchy(config, actors)
    raise ValueError("Unknown hierarchy implementation")
