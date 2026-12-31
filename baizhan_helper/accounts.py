"""多账号技能档案：每个账号单独保存 技能重数 / 当前携带 / 精耐 / 常打阶层。

存储：data/accounts.yaml
  active: 爻一爻
  accounts:
    - name: 爻一爻
      tier: 9
      skills: {引燃: 8, ...}
      carry: [引燃, 黑煞落贪狼, 飞云回转刀]
      jing: 80000
      nai: 80000

首次运行若没有 accounts.yaml，会用 config.yaml 的 profile 段自动迁移生成。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .profile import Profile


@dataclass
class Account:
    name: str = "自用"
    skills: dict = field(default_factory=dict)   # 技能名 -> 重数
    carry: list = field(default_factory=list)    # 当前携带（最多 3 个）
    jing: int | None = None
    nai: int | None = None
    tier: int = 9                                # 常打阶层（选了层数后以层数为准）
    school: str = ""                             # 门派（角色页显示/编辑）

    def to_profile(self) -> Profile:
        return Profile(
            name=self.name,
            skills={k: int(v or 0) for k, v in (self.skills or {}).items()},
            carry=list(self.carry or []),
            jing=self.jing,
            nai=self.nai,
            tier=self.tier,
        )

    def to_dict(self) -> dict:
        d = {
            "name": self.name,
            "tier": int(self.tier or 9),
            "skills": {k: int(v or 0) for k, v in (self.skills or {}).items() if int(v or 0) > 0},
            "carry": [c for c in (self.carry or []) if c],
        }
        if self.jing is not None:
            d["jing"] = int(self.jing)
        if self.nai is not None:
            d["nai"] = int(self.nai)
        if self.school:
            d["school"] = str(self.school)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Account":
        return cls(
            name=str(d.get("name") or "自用"),
            skills={str(k): int(v or 0) for k, v in (d.get("skills") or {}).items()},
            carry=[str(c) for c in (d.get("carry") or []) if c],
            jing=d.get("jing"),
            nai=d.get("nai"),
            tier=int(d.get("tier") or 9),
            school=str(d.get("school") or ""),
        )


class Accounts:
    def __init__(self, root, cfg: dict | None = None):
        self.path = Path(root) / "data" / "accounts.yaml"
        self.accounts: dict[str, Account] = {}
        self.active: str = ""
        cfg = cfg or {}
        migrated = False
        if self.path.exists():
            try:
                data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
                for a in data.get("accounts") or []:
                    acc = Account.from_dict(a)
                    self.accounts[acc.name] = acc
                self.active = str(data.get("active") or "")
            except Exception as e:
                print("[accounts] 读取 accounts.yaml 失败:", e)
                migrated = True
        if not self.accounts:
            # 从 config.yaml 的 profile 段迁移
            pcfg = cfg.get("profile") or {}
            acc = Account(
                name=str(pcfg.get("name") or "自用"),
                skills={str(k): int(v or 0) for k, v in (pcfg.get("skills") or {}).items()},
                carry=[str(c) for c in (pcfg.get("carry") or []) if c],
                jing=pcfg.get("jing"),
                nai=pcfg.get("nai"),
                tier=int(pcfg.get("tier") or 9),
            )
            self.accounts[acc.name] = acc
            self.active = acc.name
            migrated = True
        if self.active not in self.accounts:
            self.active = next(iter(self.accounts))
        if migrated:
            self.save()

    # ---------- 查询 ----------
    def names(self) -> list[str]:
        return list(self.accounts.keys())

    def current(self) -> Account:
        return self.accounts.get(self.active) or next(iter(self.accounts.values()))

    def profile(self) -> Profile:
        return self.current().to_profile()

    # ---------- 修改 ----------
    def save(self) -> bool:
        data = {
            "active": self.active,
            "accounts": [a.to_dict() for a in self.accounts.values()],
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            text = ("# 多账号技能档案（界面改动自动保存；也可手动编辑）\n"
                    + yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
            # 原子写入：避免程序退出/断电时半截文件导致下次读取失败、门派等字段丢失
            tmp = self.path.with_suffix(".yaml.tmp")
            with open(str(tmp), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(str(tmp), str(self.path))
            return True
        except Exception as e:
            print("[accounts] 保存失败:", e)
            return False

    def set_active(self, name: str) -> bool:
        if name not in self.accounts:
            return False
        self.active = name
        self.save()
        return True

    def create(self, name: str, copy_from: str | None = None) -> tuple[bool, str]:
        name = (name or "").strip()
        if not name:
            return False, "账号名不能为空"
        if name in self.accounts:
            return False, f"账号「{name}」已存在"
        src = self.accounts.get(copy_from) if copy_from else None
        if src is not None:
            acc = Account(name=name, skills=dict(src.skills), carry=list(src.carry),
                          jing=src.jing, nai=src.nai, tier=src.tier, school=src.school)
        else:
            acc = Account(name=name)
        self.accounts[name] = acc
        self.active = name
        self.save()
        return True, f"已新建账号「{name}」" + ("（复制自 " + copy_from + "）" if copy_from else "")

    def rename(self, old: str, new: str) -> tuple[bool, str]:
        old, new = (old or "").strip(), (new or "").strip()
        if old not in self.accounts:
            return False, "账号不存在"
        if not new:
            return False, "新名字不能为空"
        if new == old:
            return True, "未修改"
        if new in self.accounts:
            return False, f"账号「{new}」已存在"
        items = {}
        for k, v in self.accounts.items():
            if k == old:
                v.name = new
                items[new] = v
            else:
                items[k] = v
        self.accounts = items
        if self.active == old:
            self.active = new
        self.save()
        return True, f"已重命名为「{new}」"

    def delete(self, name: str) -> tuple[bool, str]:
        if name not in self.accounts:
            return False, "账号不存在"
        if len(self.accounts) <= 1:
            return False, "至少保留一个账号"
        del self.accounts[name]
        if self.active == name:
            self.active = next(iter(self.accounts))
        self.save()
        return True, f"已删除账号「{name}」"

    def set_school(self, school: str) -> None:
        acc = self.current()
        acc.school = str(school or "").strip()[:12]
        self.save()

    def set_skill(self, skill: str, chong: int) -> None:
        acc = self.current()
        chong = max(0, min(13, int(chong or 0)))
        if chong <= 0:
            acc.skills.pop(skill, None)
            if skill in acc.carry:
                acc.carry = [c for c in acc.carry if c != skill]
        else:
            acc.skills[skill] = chong
        self.save()

    def set_carry(self, skill: str, on: bool) -> tuple[bool, str]:
        acc = self.current()
        carry = list(acc.carry or [])
        if on:
            if skill in carry:
                return True, ""
            if len(carry) >= 3:
                return False, "最多携带 3 个技能，请先取消一个"
            if int(acc.skills.get(skill, 0) or 0) <= 0:
                return False, f"「{skill}」还没学（重数为 0），先填重数再携带"
            carry.append(skill)
        else:
            carry = [c for c in carry if c != skill]
        acc.carry = carry
        self.save()
        return True, ""
