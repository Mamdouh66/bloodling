"""Generate tests/models/tables.json: made-up predictions for tables, and the grids that upstream makes of them.

usage: python tools/gen_tables.py FOLDER [NUMBER SEED]
FOLDER has upstream's tm_config.json. It needs docling 2.159.2, and no weights: the predictions are random, many of
them wrong on purpose. With a number, it writes that many instead of the chosen ones, for a longer check.
"""
import json
import logging
import random
import sys

import numpy as np
import torch

logging.disable(logging.CRITICAL)
import docling_ibm_models.tableformer.common as common
from docling.models.base_table_model import degenerate_structure_reason
from docling_ibm_models.tableformer.data_management import tf_predictor

ECEL, FCEL, LCEL, UCEL, XCEL, NL, CHED, RHED, SROW = range(4, 13)
START, END = 2, 3
# The first cases of seed 5 that notice an error in one step or another, and a few of each kind.
SEED = 5
PICK = [28, 138, 164, 645, 710, 943, 1302, 1490, 2291, 2407, 2726, 2752, 2801, 3248, 3386, 3537, 3659, 3805, 4178, 4319, 4336, 4376, 4463, 4594, 4615, 4759, 4892, 5525, 5710, 5736, 5911, 5947]

config = common.read_config(f"{sys.argv[1]}/tm_config.json")
predictor = tf_predictor.TFPredictor.__new__(tf_predictor.TFPredictor)
predictor._config = config
predictor._device = "cpu"
predictor._prof = predictor._padding = predictor._remove_padding = False
predictor.enable_post_process = True
predictor._cell_matcher = tf_predictor.CellMatcher(config)
predictor._post_processor = tf_predictor.MatchingPostProcessor(config)
predictor._init_word_map()
predictor._prepare_image = lambda image: None
predictor._model = type("Model", (), {})()

rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else SEED)


def structure(rows, cols, kind):
    """A grid of tags, with some cells over more than one place."""
    grid = [
        [rnd.choices([FCEL, ECEL, CHED if y == 0 else FCEL, RHED if x == 0 else FCEL, SROW], [8, 2, 3, 2, 0.2])[0] for x in range(cols)]
        for y in range(rows)
    ]
    for _ in range(rnd.choice([0, 0, 1, 2, 4]) if kind in ("spans", "overlaps", "broken") else 0):
        y, x, h, w = rnd.randrange(rows), rnd.randrange(cols), rnd.choice([1, 1, 2, 3]), rnd.choice([1, 2, 2, 3])
        for j in range(y, min(rows, y + h)):
            for i in range(x, min(cols, x + w)):
                if (j, i) != (y, x):
                    grid[j][i] = LCEL if j == y else UCEL if i == x else XCEL
        if kind == "overlaps" and h > 1 and w > 1:
            for i in range(x + 1, min(cols, x + w)):
                grid[y][i] = rnd.choice([LCEL, XCEL])
            if x + 2 < cols:
                # A second one inside the first.
                grid[y][x + 1], grid[y + 1 if y + 1 < rows else y][x + 1] = XCEL, FCEL
    return grid


def damage(tags):
    for _ in range(rnd.choice([1, 2, 5])):
        k = rnd.randrange(len(tags))
        what = rnd.random()
        if what < 0.4:
            tags[k] = rnd.choice([ECEL, FCEL, LCEL, UCEL, XCEL, NL, CHED, 0])
        elif what < 0.7 and len(tags) > 1:
            del tags[k]
        else:
            tags.insert(k, rnd.choice([ECEL, FCEL, LCEL, UCEL, XCEL, NL]))


def make():
    kind = rnd.choice(["plain", "spans", "overlaps", "broken", "swapped", "swapped"])
    # Tables whose cells are in the wrong order in some rows, often with lines.
    swapped = kind == "swapped"
    rows, cols = (rnd.randint(2, 7), rnd.randint(2, 6)) if swapped else (rnd.randint(1, 7), rnd.randint(1, 6))
    grid = structure(rows, cols, kind)
    undivided = None
    if swapped and cols > 2 and rows > 3 and rnd.random() < 0.6:
        y, x = rnd.randrange(rows), rnd.randrange(cols - 1)
        grid[y][x : x + 2] = [rnd.choice([FCEL, CHED, ECEL, ECEL]), LCEL]
        if rnd.random() < 0.6:
            undivided = (y, x + 1)
    tags = [t for row in grid for t in (*row, NL)]
    if kind == "broken":
        damage(tags)

    width, height = 400, rnd.choice([500, 612, 1100])
    left, top = rnd.randrange(10, 60, 2), rnd.randrange(10, 60, 2)
    w, h = rnd.randrange(120, 300, 2), rnd.randrange(80, 400, 2)
    if swapped:
        xs, ys = [i / cols for i in range(cols + 1)], [i / rows for i in range(rows + 1)]
    else:
        xs = [0, *sorted(v / 40 for v in rnd.sample(range(1, 40), cols - 1)), 1]
        ys = [0, *sorted(v / 40 for v in rnd.sample(range(1, 40), rows - 1)), 1]
    noise = rnd.choice([0, 0.005, 0.02] if swapped else [0, 0.01, 0.05, 0.2])
    turned = [swapped and LCEL not in row and rnd.random() < 0.4 for row in grid]
    boxes, words = [], []
    for y in range(rows):
        for x in range(cols):
            if grid[y][x] in (LCEL, UCEL, XCEL):
                continue
            across = down = 1
            while x + across < cols and grid[y][x + across] in (LCEL, XCEL):
                across += 1
            while y + down < rows and grid[y + down][x] == UCEL:
                down += 1
            k = (x + 1) % cols if turned[y] else x
            box = [xs[k] + 0.01, ys[y] + 0.01, xs[min(k + across, cols)] - 0.01, ys[y + down] - 0.01]
            box = [v + rnd.uniform(-noise, noise) for v in box]
            boxes.append([(box[0] + box[2]) / 2, (box[1] + box[3]) / 2, box[2] - box[0], box[3] - box[1]])
            if grid[y][x] == ECEL and rnd.random() > 0.1:
                continue
            for _ in range(1 if swapped else rnd.choice([1, 1, 2, 3, 0])):
                if swapped:
                    l, t = left + w * (xs[x] + xs[x + 1]) / 2 - 4, top + h * (ys[y] + ys[y + 1]) / 2 - 3
                    words.append([l, t, l + rnd.uniform(3, 8), t + rnd.uniform(4, 6)])
                else:
                    l = left + w * rnd.uniform(xs[x] + 0.02, xs[x + across] - 0.02)
                    t = top + h * rnd.uniform(ys[y] + 0.02, ys[y + down] - 0.02)
                    words.append([l, t, l + rnd.uniform(3, 40), t + rnd.uniform(4, 12)])
    if not swapped or rnd.random() < 0.3:
        for _ in range(rnd.choice([0, 0, 1, 4])):
            l, t = rnd.uniform(0, 380), rnd.uniform(0, 460)
            words.append([l, t, l + rnd.uniform(0, 30), t + rnd.uniform(1, 12)])
    if rnd.random() < 0.15:
        boxes = boxes[:-1] if rnd.random() < 0.5 else boxes + [[0.5, 0.5, 0.1, 0.1]] * rnd.choice([1, 2])
    if not words or not boxes:
        return None
    lines = []
    if swapped and rnd.random() < 0.7:
        for i, x in enumerate(xs):
            l, thick = round(left + w * x), rnd.choice([1, 2, 3])
            for y in range(rows):
                if (y, i) != undivided:
                    lines.append([l, round(top + h * ys[y]), l + thick, round(top + h * ys[y + 1]) + 1])
        for y in ys:
            t = round(top + h * y)
            lines.append([left, t, left + w + 1, t + rnd.choice([1, 2])])
        if rnd.random() < 0.5:
            words = [[l, t, l + w * 2.1 / cols * rnd.random(), b] for l, t, _, b in words]
    if swapped and rnd.random() < 0.5:
        rnd.choice(words)[2] += w / cols * rnd.uniform(0.2, 0.6)
    # Eighths of a pixel, so that points in 32-bit floats are exact.
    words = [[round(v * 8) / 8 for v in word] for word in words]
    classes = [2 if rnd.random() < 0.9 else rnd.choice([0, 1]) for _ in boxes]
    ink = rnd.choice([0, 90, 200])
    return dict(
        size=[width, height], table=[left, top, left + w, top + h], tags=tags, boxes=boxes, classes=classes, words=words, lines=lines, ink=ink
    )


def answer(case):
    """What upstream makes of a case."""
    width, height = case["size"]
    image = np.full((height, width, 3), 255, np.uint8)
    for l, t, r, b in case["lines"]:
        image[t:b, l:r] = [case["ink"], case["ink"] // 2, case["ink"]]
    boxes = torch.tensor(case["boxes"], dtype=torch.float32)
    classes = torch.nn.functional.one_hot(torch.tensor(case["classes"]), 3)
    predictor._model.predict = lambda *_: ([START, *case["tags"], END], classes, boxes)
    tokens = [dict(id=i, text="a", bbox=dict(zip("ltrb", word))) for i, word in enumerate(case["words"])]
    page = dict(width=width, height=height, image=image, tokens=tokens)
    result = predictor.multi_table_predict(page, [[float(v) for v in case["table"]]])[0]
    details, cells = result["predict_details"], result["tf_responses"]
    case["rows"], case["cols"] = details["num_rows"], details["num_cols"]
    if degenerate_structure_reason(["nl" if t == NL else "fcel" for t in case["tags"]], config["predict"]["max_steps"]):
        case["rows"], case["cols"], cells = 0, 0, []
    # Upstream shrinks the page to 1024 rows and the box of the table with it, and back. The last bit can decide a tie.
    case["table"] = [v * (1024 / height) / (1024 / height) for v in case["table"]]
    # The boxes as sides, which is what the model part hands over.
    case["boxes"] = [[float(str(v)) for v in box] for box in tf_predictor.u.box_cxcywh_to_xyxy(boxes).numpy()]
    case["cells"] = [
        [c["start_row_offset_idx"], c["start_col_offset_idx"], c["row_span"], c["col_span"], int(c["column_header"]), int(c["row_header"]), int(c["row_section"])]
        + [round(c["bbox"][side], 4) for side in "ltrb"]
        for c in cells
    ]
    return case


many = int(sys.argv[2]) if len(sys.argv) > 2 else 0
cases = []
while len(cases) < (many or max(PICK) + 1):
    case = make()
    if case:
        cases.append(answer(case))
with open("tests/models/tables.json", "w") as out:
    out.write("[\n" + ",\n".join(json.dumps(c, separators=(",", ":")) for c in (cases if many else [cases[i] for i in PICK])) + "\n]\n")
