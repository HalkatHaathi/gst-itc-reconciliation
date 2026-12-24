def report(true: list, pred: list) -> dict:
    """Per-class precision and recall (None when undefined), accuracy and a confusion matrix of true -> predicted counts."""
    classes = sorted(set(true) | set(pred))
    confusion: dict = {}
    for t, p in zip(true, pred):
        confusion.setdefault(t, {}).setdefault(p, 0)
        confusion[t][p] += 1
    per = {}
    for c in classes:
        tp = confusion.get(c, {}).get(c, 0)
        support, predicted = true.count(c), pred.count(c)
        per[c] = {"precision": tp / predicted if predicted else None, "recall": tp / support if support else None,
                  "support": support, "predicted": predicted}
    return {"n": len(true), "accuracy": sum(t == p for t, p in zip(true, pred)) / len(true) if true else None,
            "classes": per, "confusion": {t: dict(sorted(v.items())) for t, v in sorted(confusion.items())}}
