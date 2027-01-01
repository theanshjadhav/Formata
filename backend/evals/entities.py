"""Synthetic organization pairs. Tune on dev only, report independent test counts."""

from app.workspace.entities import THRESHOLD, candidates

DEV = [
    ("Summit Labs", "Summit Laboratories", True),
    ("Apex Auto", "Apex Automotive", True),
    ("Redwood Trading", "Redwod Trading", True),
    ("Northstar Foods", "Northstr Foods", True),
    ("Beacon Intl", "Beacon International", True),
    ("Pine Corp", "Pine Corporation", True),
    ("River East", "River West", False),
    ("Capital Bank", "Capital Books", False),
    ("Meridian Air", "Meridian Art", False),
    ("Summit Labs", "Summit Legal", False),
    ("Pine Corp", "Pine Court", False),
    ("Bay Auto", "Oak Auto", False),
]
TEST = [
    ("Orchid Tech", "Orchid Technologies", True),
    ("Harbor Freight", "Harbor Shipping", True),
    ("Cobalt Ltd", "Cobalt Limited", True),
    ("Maple Medical", "Maple Healthcare", True),
    ("Westfield Parts", "Westfeld Parts", True),
    ("Falcon Supply", "Falon Supply", True),
    ("Grove Media", "Grove Metal", False),
    ("Ocean Bank", "Ocean Bay", False),
    ("Pacific Foods", "Pacific Goods", False),
    ("Orchid Tech", "Orchid Travel", False),
    ("Cobalt Ltd", "Quartz Ltd", False),
    ("Central Clinic East", "Central Clinic West", False),
]


def counts(pairs, threshold):
    tp = fp = fn = 0
    for a, b, label in pairs:
        match = (
            any(p.score >= threshold for p in candidates([a, b]))
            if threshold
            else a == b
        )
        tp += match and label
        fp += match and not label
        fn += not match and label
    return tp, fp, fn


def tune():
    def rank(threshold):
        tp, fp, fn = counts(DEV, threshold)
        return 2 * tp / (2 * tp + fp + fn), threshold

    return max([i / 100 for i in range(70, 101)], key=rank)


if __name__ == "__main__":
    print("Tuned", tune(), "configured", THRESHOLD)
    for split in (DEV, TEST):
        print("TP FP FN", "exact", counts(split, None), "review", counts(split, tune()))
