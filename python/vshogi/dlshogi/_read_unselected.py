from ast import literal_eval

import numpy as np
import pandas as pd


def read_unselected(
    tsv_path: str,
    df_kifu: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Read unselected action values and combine them with kifu weights.

    Parameters
    ----------
    tsv_path : str
        Path to a TSV file containing ``sfen`` and ``action_values`` columns.
        The path must not contain ``kifu``.
    df_kifu : pandas.DataFrame, optional
        Dataframe of kifu rows used to verify SFEN positions and supply
        position weights. The dataframe must contain ``sfen`` and may
        contain ``weight``. If omitted, weights are read from the TSV
        dataframe, by default None.

    Returns
    -------
    pd.DataFrame
        Flattened action-value records containing ``sfen``, ``value``, and
        ``weight`` columns, with an additional ``value01`` column. ``value01``
        scales ``value`` from ``[-1, 1]`` to ``[0, 1]``.

    Raises
    ------
    AssertionError
        If ``tsv_path`` contains ``kifu`` or a TSV row and kifu row do not
        have matching SFEN strings.
    TypeError
        If an ``action_values`` entry cannot be parsed as a dictionary.
    """
    assert "kifu" not in tsv_path
    df = pd.read_csv(
        tsv_path,
        sep="\t",
        dtype={"sfen": str, "action_values": str},
    )
    if df_kifu is None:
        df_kifu = df
    data = []
    for (_, row), (_, row_kifu) in zip(df.iterrows(), df_kifu.iterrows()):
        assert row["sfen"] == row_kifu["sfen"]
        action_values: dict = literal_eval(row["action_values"])
        if not isinstance(action_values, dict):
            msg = f"{tsv_path} contained invalid row: {row}"
            raise TypeError(msg)
        weight = row_kifu.get("weight", 1.0)
        for d in action_values.values():
            data.append(
                {
                    "sfen": d["sfen"],
                    "value": d["value"],
                    "weight": d["weight"] * weight,
                }
            )
    out = pd.DataFrame(data)
    out["value01"] = out["value"].apply(
        lambda v: np.clip((v + 1) / 2, 0.0, 1.0)
    )
    return out
