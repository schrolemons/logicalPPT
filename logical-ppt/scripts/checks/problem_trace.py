"""Check the chain from an explicit research issue to a method and its evidence."""
def check(plan, profile):
    issues=plan.get("issues",{})
    claims=plan.get("claims",{})
    pages={p["id"]:p for p in plan.get("pages",[])}
    errors=[]
    if not issues:
        errors.append("ISSUE: 缺少来自本文的核心问题")
    for key,issue in issues.items():
        if not isinstance(issue,str) or not issue.strip():
            errors.append(f"ISSUE: {key} 缺少可回答的问题")
        if not any(c.get("issue")==key for c in claims.values()):
            errors.append(f"ISSUE_ORPHAN: {key} 没有方法主张")
    for key,claim in claims.items():
        if claim.get("issue") not in issues or not claim.get("statement"):
            errors.append(f"CLAIM_ROOT: {key} 未指向核心问题或缺少主张")
        page=pages.get(claim.get("method_page"),{})
        if claim.get("method_anchor") not in [b.get("anchor") for b in page.get("blocks",[])]:
            errors.append(f"METHOD_ANCHOR: {key} 的机制未落到可见组件")
        es=[e for e in plan.get("evidence",[]) if e.get("claim")==key]
        if not es and not claim.get("unverified_reason"):
            errors.append(f"UNTESTED: {key} 缺少证据或待验证说明")
        for e in es:
            if page and e.get("page") in pages and list(pages).index(e["page"]) < list(pages).index(page["id"]):
                errors.append(f"ORDER: {key} 证据出现在方法概述之前")
    return errors
