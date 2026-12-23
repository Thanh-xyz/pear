"""Presentation only for AP518; metrics and membership belong to the harness."""


def panel_caption(metrics):
    lines = []
    for mode in dict.fromkeys(row['panel'] for row in metrics):
        counts = {(r['n_samples'], r['n_groups'], r['n_positive'], r['n_negative'])
                  for r in metrics if r['panel'] == mode}
        if len(counts) == 1:
            n, groups, positive, negative = counts.pop()
            detail = f'n={n} samples, {groups} groups ({positive}+/{negative}−) per level'
        else:
            detail = 'denominators vary by nominal fraction; see metrics table'
        lines.append(f'{mode.replace("_", " ")}: {detail}')
    return '\n'.join(lines)


def interpretation(metrics):
    lines = ['## Interpretation from current panel membership',
             'Nominal train labels only; no training is performed. ROC AUC is unitless.']
    for row in metrics:
        auc = 'undefined (' + str(row['reason']) + ')' if row['auc'] is None else f"{row['auc']:.6g}"
        lines.append(
            f"- {row['panel']} @ {row['fraction'] * 100:g}%: AUC={auc}; "
            f"n={row['n_samples']} samples / {row['n_groups']} groups / "
            f"{row['n_positive']} positive / {row['n_negative']} negative.")
    return '\n'.join(lines)
