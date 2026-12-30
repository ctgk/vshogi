import io
import os
import typing as tp
import warnings
from collections.abc import Callable
from contextlib import redirect_stdout
from glob import glob
from time import sleep, time

import litert_torch
import click as cl
import numpy as np
import pandas as pd
import torch as th

import vshogi as vs
from vshogi.dlshogi import (
    read_kifu,
    read_unselected,
    Data,
    PolicyValueFunction,
    PolicyValueNetwork,
    ReplayBuffer,
)


class _NetworkTrainer:
    def __init__(self, **kwargs) -> None:
        shogi_module = getattr(vs, kwargs["shogi"])
        self._game_class: type[vs.Game] = getattr(shogi_module, "Game")
        self._device: tp.Literal["cpu", "cuda", "mps"] = kwargs["device"]
        self._network: dict = {
            k.removeprefix("network_"): v
            for k, v in kwargs.items()
            if k.startswith("network_")
        }
        self._optimization = {
            k.removeprefix("optimization_"): v
            for k, v in kwargs.items()
            if k.startswith("optimization_")
        }
        self._loss = {
            k.removeprefix("loss_"): v
            for k, v in kwargs.items()
            if k.startswith("loss_")
        }

        if "beta2" not in self._optimization:
            self._optimization["beta2"] = 0.999 ** (
                self._optimization["minibatch"] / 1024
            )  # https://arxiv.org/abs/2507.07101

        self._buffer = ReplayBuffer(
            buffer_size=kwargs["max_dataset_size"] // 2,
            dedupe=kwargs["dedupe_dataset"],
            weight=kwargs["loss_importance_weight"],
            max_weight=kwargs["loss_maximum_importance"],
            feature_promotion_zone=kwargs["network_promotion_zone"],
        )
        self._min_dataset_size = kwargs["min_dataset_size"]
        self._keep_previous_end_games = kwargs["keep_previous_end_games"]
        self._reset_rate = kwargs["reset_rate"]

    def __call__(
        self,
        model_path: str,
        prev_model_paths: list[str | None],
        kifu_path_pattern: str = "datasets/dataset_*/kifu_*.tsv",
    ) -> None:
        if not os.path.isdir(os.path.dirname(model_path)):
            os.makedirs(os.path.dirname(model_path))
        if len(prev_model_paths) == 0:
            network, optimizer = self._network_and_optimizer(
                candidate_path=[model_path, None]
            )
            edge_model = self._to_edge_model(network)
            with redirect_stdout(io.StringIO()):
                edge_model.export(model_path.replace(".pth", ".tflite"))
            return
        index = int(model_path.split("/")[-1].split("_")[1].split(".")[0])
        kifu_dir = "/".join(
            kifu_path_pattern.replace("*", f"{index:04d}", 1).split("/")[:-1]
        )
        if not os.path.isdir(kifu_dir):
            print(f"{kifu_dir} still not found")
        kifu_path_pattern = os.path.join(
            kifu_dir, kifu_path_pattern.split("/")[-1]
        )
        self._distill_buffer_if_new_dir(
            prev_model_paths,
            kifu_path_pattern,
        )
        self._add_data_from_kifu(kifu_path_pattern)
        if len(self._buffer) == 0:
            sleep(0.1)
            return
        network, optimizer = self._network_and_optimizer(
            candidate_path=[model_path, prev_model_paths[0]]
        )
        loss_history = self._train(network, optimizer, model_path)
        if os.path.isdir(kifu_dir) and (
            len(self._buffer) > self._min_dataset_size
        ):
            if (len(loss_history) > 1) and (
                loss_history[0] * (1 + self._reset_rate) < loss_history[-1]
            ):
                print("Resetting network weights")
                self._add_data_from_kifu(kifu_path_pattern)
                network, optimizer = self._network_and_optimizer()
                self._train(network, optimizer, model_path)
            edge_model = self._to_edge_model(network)
            with redirect_stdout(io.StringIO()):
                edge_model.export(model_path.replace('.pth', '.tflite'))

    def _network_and_optimizer(
        self, candidate_path: list = []
    ) -> tp.Tuple[th.nn.Module, th.optim.Optimizer]:
        network = PolicyValueNetwork(
            game_class=self._game_class,
            hidden_channels=self._network["hiddens"],
            bottleneck_channels=self._network["bottlenecks"],
            num_backbone_blocks=self._network["blocks"],
            feature_promotion_zone=self._network["promotion_zone"],
            attention_groups=self._network["attention_groups"],
        )
        optimizer = th.optim.AdamW(
            network.parameters(),
            lr=self._optimization["learning_rate"],
            betas=(0.9, self._optimization["beta2"]),
        )
        for path in candidate_path:
            if path is None:
                continue
            try:
                checkpoint = th.load(path)
                network.load_state_dict(checkpoint["state_dict"])
                optimizer.load_state_dict(checkpoint["optimizer"])
            except Exception:
                if path == candidate_path[0]:
                    if os.path.exists(path):
                        warnings.warn(f"Failed to load: {path}")
                else:
                    if not os.path.exists(path):
                        warnings.warn(f"FileNotFound: {path}")
            else:
                print(f"Loaded file: {path}")
                break
        return network, optimizer

    def _read_kifu_list(
        self,
        kifu_list: list[str],
        duration_sec: int = 120,
    ) -> list[Data]:
        new_data: list[Data] = []
        if len(kifu_list) == 0:
            return new_data
        start = time()
        for kifu_path in kifu_list:
            if (time() - start) > duration_sec:
                break
            try:
                out = self._read_kifu(kifu_path)
            except Exception as e:
                warnings.warn(f"Failed to read {kifu_path}, because {e}")
                out = None
            if out is not None:
                new_data.extend(out)
                os.rename(kifu_path, kifu_path + ".loaded")
        return new_data

    def _read_kifu(self, path: str) -> list[Data]:
        df = read_kifu(
            path,
            result_backup_rate=1.0 - self._loss["q_ratio"],
            lambda_=self._loss["lambda"],
            discount_factor=self._loss["discount_factor"],
            follow_any_path=(self._loss["backup_path"] == "any"),
            importance_decay={"off": 1.0}.get(
                self._loss["importance_decay"], self._loss["importance_decay"]
            ),
            min_weight=self._loss["minimum_importance"],
        )
        out = [
            Data(
                sfen=row["sfen"],
                policy=row["policy"],
                value01=row["value01"],
                weight=row["weight"],
                malignancy=row["malignancy"],
            )
            for _, row in df.iterrows()
        ]
        if os.path.exists(path.replace("kifu", "unselected")):
            df_unselected = read_unselected(
                path.replace("kifu", "unselected"),
                df_kifu=df,
            )
            out += [
                Data(
                    sfen=row["sfen"],
                    policy={},
                    value01=row["value01"],
                    weight=row["weight"],
                )
                for _, row in df_unselected.iterrows()
            ]
        return out

    def _clear_buffer_if_new_dir(self, kifu_path_pattern: str) -> None:
        if not glob(kifu_path_pattern + ".loaded"):
            print("Removing data from previous policy", end="\r")
            if self._keep_previous_end_games:
                self._buffer._buffer = [
                    d
                    for d in self._buffer._buffer
                    if (np.abs(d.value01 - 0.5) > 0.49) and (d.policy == {})
                ]
            else:
                self._buffer._buffer = []

    def _distill_buffer_if_new_dir(
        self,
        prev_model_paths: list[str],
        kifu_path_pattern: str,
    ) -> None:
        a = self._loss["distill_alpha"]
        if glob(kifu_path_pattern + ".loaded"):
            return
        if len(prev_model_paths) == 0 or (a < 1e-5):
            self._buffer._buffer = []
            return
        for d in self._buffer._buffer:
            d.malignancy *= min(d.malignancy, 0.9)
        self._buffer._buffer = [
            d for d in self._buffer._buffer if d.malignancy > 0.5
        ]
        pv_func = (
            None
            if prev_model_paths[0] is None
            else PolicyValueFunction(
                prev_model_paths[0].replace(".pth", ".tflite")
            )
        )
        self._buffer._buffer = [
            self._distill(pv_func, d) for d in self._buffer._buffer
        ]
        for model_path in prev_model_paths[1:]:
            pv_func = (
                None
                if model_path is None
                else PolicyValueFunction(model_path.replace(".pth", ".tflite"))
            )
            for data in self._buffer._buffer:
                data.merge(self._distill(pv_func, data), weight=a)

    def _distill(
        self,
        pv_func: PolicyValueFunction | None,
        data: Data,
    ) -> Data:
        g = self._game_class(data.sfen)
        if pv_func is None:
            p_logits, v = np.zeros(g.num_dlshogi_policy), 0.0
        else:
            p_logits, v = pv_func(g)
        policy = g.masked_softmax(p_logits)
        value01 = float(np.clip(0.5 * (v + 1), 0, 1))
        out = Data(
            sfen=data.sfen,
            policy=policy,
            value01=value01,
            weight=0.0,
            count=0,
        )
        return out

    def _add_data_from_kifu(self, kifu_path_pattern: str) -> None:
        kifu_list = glob(kifu_path_pattern)
        new_data = self._read_kifu_list(kifu_list)
        for d in new_data:
            self._buffer.add(d)

    def _print_dataset(self) -> None:
        print(f"Dataset Length = {len(self._buffer)}")
        data = {}
        for b in self._buffer._buffer:
            if b.count == 0:
                continue
            if b.sfen not in data:
                data[b.sfen] = {"value": [], "weight": 0.0}
            for _ in range(b.count):
                data[b.sfen]["value"].append(2 * b.value01 - 1)
            data[b.sfen]["weight"] += (
                b._max_of_weights
                if self._loss["importance_weight"] == "max"
                else b.weight
            )

        df_summary = pd.DataFrame(
            [
                {
                    "sfen": sfen,
                    "count": len(a["value"]),
                    "value": np.mean(a["value"]),
                    "weight": a["weight"],
                }
                for sfen, a in data.items()
            ]
        )
        if len(df_summary):
            with pd.option_context(
                'display.width', None, 'display.max_colwidth', None
            ):
                print(
                    df_summary.sort_values(by="count", ascending=False).head(
                        n=10
                    )
                )

    def _train(
        self,
        network: th.nn.Module,
        optimizer: th.optim.Optimizer,
        path: str,
    ) -> list[float]:
        self._print_dataset()
        print(f"Start training: {path}")
        device = th.device(self._device)
        network.to(device)
        for state in optimizer.state.values():
            for k, v in state.items():
                if isinstance(v, th.Tensor) and v.device != device:
                    state[k] = v.to(device)
        dataloader = th.utils.data.DataLoader(
            self._buffer,
            batch_size=self._optimization["minibatch"],
            shuffle=True,
            drop_last=True,
        )
        loss_history = vs.dlshogi.train(
            network,
            dataloader,
            optimizer,
            epochs=self._optimization["epochs"],
            coeff_policy_loss=self._loss["coeff_policy"],
            coeff_entropy_regularization=self._loss["coeff_entropy"],
        )
        network.to(th.device("cpu"))
        print(f"Saving trained parameters: {path}")
        state = {
            "state_dict": network.state_dict(),
            "optimizer": optimizer.state_dict(),
        }
        th.save(state, path)
        return loss_history

    def _to_edge_model(self, network: th.nn.Module) -> tp.Any:
        sample_inputs = th.randn(
            1,
            self._game_class.feature_channels
            + self._buffer._feature_promotion_zone,
            *self._game_class.dlshogi_feature_shape[1:],
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with redirect_stdout(io.StringIO()):
                edge_model = litert_torch.convert(
                    network.eval(), (sample_inputs,)
                )
        return edge_model

    @staticmethod
    def _engine(tflite_path: str) -> vs.engine.Engine:
        name: str = tflite_path.split("/")[-1].split(".")[0]
        if os.path.exists(tflite_path):
            return vs.engine.AlphaZero(
                PolicyValueFunction(tflite_path),
                name=name,
            )
        else:
            msg = f"FileNotFound: {tflite_path}"
            warnings.warn(msg)
            return vs.engine.AlphaZero(name=f"{name}_not_found")

    @classmethod
    def wrap_options(cls, prefix: str = "") -> Callable:
        if prefix and (not prefix.endswith("-")):
            prefix = prefix + "-"
        wrappers = list(cls._get_cli_options(prefix).values())

        def decorator(func: Callable) -> Callable:
            for wrap in reversed(wrappers):
                func = wrap(func)
            return func

        return decorator

    @staticmethod
    def _get_cli_options(prefix: str = "") -> dict[str, tp.Callable]:
        options = {
            "device": cl.option(
                f"--{prefix}device",
                default='cpu',
                type=cl.Choice(['cpu', 'cuda', 'mps']),
                show_default=True,
            ),
            "network-hiddens": cl.option(
                f"--{prefix}network-hiddens",
                type=int,
                callback=lambda ctx, param, value: (
                    value
                    if value is not None
                    else {
                        "minishogi": 64,
                        "judkins_shogi": 64,
                        "shogi": 128,
                    }.get(ctx.params.get("shogi"), 128)
                ),
                help=(
                    "Number of hidden channels in the backbone network. "
                    "Defaults: minishogi=64, judkins_shogi=64, shogi=128."
                ),
            ),
            "network-bottlenecks": cl.option(
                f"--{prefix}network-bottlenecks",
                type=int,
                callback=lambda ctx, param, value: (
                    value
                    if value is not None
                    else {
                        "minishogi": 32,
                        "judkins_shogi": 32,
                        "shogi": 64,
                    }.get(ctx.params.get("shogi"), 64)
                ),
                help=(
                    "Number of bottleneck channels in the backbone network. "
                    "Defaults: minishogi=32, judkins_shogi=32, shogi=64."
                ),
            ),
            "network-blocks": cl.option(
                f"--{prefix}network-blocks",
                type=int,
                callback=lambda ctx, param, value: (
                    value
                    if value is not None
                    else {
                        "minishogi": 3,
                        "judkins_shogi": 4,
                        "shogi": 8,
                    }.get(ctx.params.get("shogi"), 8)
                ),
                help=(
                    "Number of residual blocks in the backbone network. "
                    "Defaults: minishogi=3, judkins_shogi=4, shogi=8."
                ),
            ),
            "network-attention-groups": cl.option(
                f"--{prefix}network-attention-groups",
                default=8,
                show_default=True,
                help="Number of attention groups in the network",
            ),
            "network-promotion-zone": cl.option(
                f"--{prefix}network-promotion-zone",
                default=False,
                show_default=True,
                help="Include promotion zone feature if true",
            ),
            "optimization-epochs": cl.option(
                f"--{prefix}optimization-epochs", default=5, show_default=True
            ),
            "optimization-minibatch": cl.option(
                f"--{prefix}optimization-minibatch",
                default=32,
                show_default=True,
            ),
            "optimization-learning-rate": cl.option(
                f"--{prefix}optimization-learning-rate",
                default=1e-2,
                show_default=True,
            ),
            "loss-q-ratio": cl.option(
                f"--{prefix}loss-q-ratio",
                default=1.0,
                show_default=True,
                help=(
                    "Blends game outcome z with search evaluation q for the "
                    "value target: q_ratio * q + (1 - q_ratio) * z. "
                    "Set to 0.0 for the original AlphaZero, or increase "
                    "it to train against search estimates (LC0 style)."
                ),
            ),
            "loss-lambda": cl.option(
                f"--{prefix}loss-lambda",
                default=0.6,
                show_default=True,
                help=(
                    "Lambda for computing lambda-returns from MCTS Q-values. "
                    "0.0 uses one-step bootstrapping (raw Q), while larger "
                    "values mix longer-horizon alternating backups. "
                    "Use with non-zero q_ratio."
                ),
            ),
            "loss-discount-factor": cl.option(
                f"--{prefix}loss-discount-factor",
                default=0.95,
                type=float,
                show_default=True,
                help=(
                    "Discount factor gamma used in target computation. 1.0 "
                    "keeps undiscounted returns (or values), while smaller "
                    "values down-weight distant future outcomes (or values)."
                ),
            ),
            "loss-importance-decay": cl.option(
                f"--{prefix}loss-importance-decay",
                default="policy^0.5",
                type=cl.Choice(["off", "policy", "policy^2", "policy^0.5"]),
                show_default=True,
                help=(
                    "Controls position importance. 'off' leaves all positions "
                    "equally weighted; 'policy' assigns each position the "
                    "cumulative probability of replaying the recorded moves "
                    "from that position to the end of the game, normalized "
                    "by each position's policy maximum."
                ),
            ),
            "loss-maximum-importance": cl.option(
                f"--{prefix}loss-maximum-importance",
                default=10.0,
                type=float,
                show_default=True,
                help="",
            ),
            "loss-minimum-importance": cl.option(
                f"--{prefix}loss-minimum-importance",
                default=0.01,
                type=float,
                show_default=True,
                help="",
            ),
            "loss-importance_weight": cl.option(
                f"--{prefix}loss-importance-weight",
                default="uniform",
                type=cl.Choice(["sum", "max", "uniform"]),
                show_default=True,
                help="",
            ),
            "loss-backup": cl.option(
                f"--{prefix}loss-backup-path",
                default="any",
                type=cl.Choice(['any', 'best']),
                show_default=True,
                help=(
                    "Backup policy used when constructing lambda-return "
                    "targets from MCTS Q-values. 'any' follows sampled "
                    "continuation paths, while 'best' follows only the "
                    "principal variation (best-action path)."
                ),
            ),
            "loss-coeff-policy": cl.option(
                f"--{prefix}loss-coeff-policy", default=0.1, show_default=True
            ),
            "loss-coeff-entropy": cl.option(
                f"--{prefix}loss-coeff-entropy",
                default=0.1,
                show_default=True,
                help="Coefficient for policy entropy regularization.",
            ),
            "loss-distill-alpha": cl.option(
                f"--{prefix}loss-distill-alpha",
                default=0.0,
                show_default=True,
                help="",
            ),
            "max-dataset-size": cl.option(
                f"--{prefix}max-dataset-size",
                default=100000,
                show_default=True,
                help=(
                    "Maximum number of samples stored in the replay buffer "
                    "for training."
                ),
            ),
            "min-dataset-size": cl.option(
                f"--{prefix}min-dataset-size",
                default=0,
                show_default=True,
                help=(
                    "Minimum number of samples required in the replay buffer "
                    "before starting training."
                ),
            ),
            "dedupe-dataset": cl.option(
                f"--{prefix}dedupe-dataset",
                default=True,
                show_default=True,
                help="",
            ),
            "keep-previous-end-games": cl.option(
                f"--{prefix}keep-previous-end-games",
                default=False,
                type=cl.BOOL,
                show_default=True,
                help=(
                    "Keep terminal end-game samples from the previous policy "
                    "when loading a new policy's kifu data."
                ),
            ),
            "reset-rate": cl.option(
                f"--{prefix}reset-rate",
                default=0.0,
                type=float,
                show_default=True,
                help=(
                    "Reset training from the new policy and reload kifu data "
                    "when the final training loss exceeds the initial loss "
                    "by this fraction."
                ),
            ),
        }
        return options
