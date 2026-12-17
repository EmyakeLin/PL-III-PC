"""Compare each new printing against the untouched original with a fixed opening draw."""
import json
import random
from collections import Counter
import unittest

from game import Game
from loader import PACKS
from tests.pls_archive import PRINTINGS, load_with_printings
from player.player import Player


def entries(obj, path=""):
    if isinstance(obj, list):
        for number, child in enumerate(obj, 1):
            yield from entries(child, f"{path}/{number}")
    elif isinstance(obj, dict):
        for key, child in obj.items():
            if key in ("entries","actions"):
                for index, spec in enumerate(child, 1):
                    yield f"{path}/{key}/{index}", spec
            elif key not in ("operation", "when"):
                yield from entries(child, f"{path}/{key}")


def opening(spec, seed):
    a, b = Player(1,"A"), Player(2,"B")
    game = Game([a,b], rng=random.Random(seed))
    game.first_player = a
    game.deploy_rosters([[spec], [dict(id="partner",name="B",rank="NORMAL",max_hp=24,skills=[])]])
    game.start_turn()
    actor = a.characters[0]
    return (actor.hp, actor.max_hp, actor.lightcore_hp, actor.max_duels, a.available_cost,
            actor.available_cost, actor.shield, actor.speed, actor.statuses.copy(), actor.ability_effects.copy(),
            [card.id for card in a.cardspace.hand.content], [card.id for card in a.cardspace.draw.content],
            [card.id for card in a.cardspace.out_of_combat.content], len(game.context.scheduled_effects))


def compare():
    player_data = {c["id"]:c for c in load_with_printings()}
    originals = {}
    copies = []
    for p in sorted(PACKS.glob("*.json")) + list(PRINTINGS):
        doc = json.loads(p.read_text("utf-8-sig"))
        for c in doc.get("characters",[]):
            if p.stem.endswith("_plscript"):
                copies.append((c,doc,p))
            else:
                originals[c["id"]]=(c,p)
    results=[]
    for c,doc,p in copies:
        rid=c['rules_id']
        base,source=originals[rid]
        assert c["id"]==rid+"_plscript" and c["name"]==base["name"]+" plscript"
        entries_before=dict(entries(base))
        entries_after=dict(entries(c))
        assert entries_before.keys()==entries_after.keys(),c['name']
        summary=Counter()
        details=[]
        for key,old in entries_before.items():
            new=entries_after[key]
            if isinstance(old,str):
                assert new==old,(key,c["name"])
                summary["printed"]+=1
                continue
            assert new.get('trigger')==old.get('trigger') and old.get("description")==new.get("description"),(c["name"],key)
            action=new.get('operation',{})
            script=action.get("plscript") if isinstance(action,dict) else None
            kind="plscript" if script else "native"
            summary[kind]+=1
            details.append(dict(path=key,trigger=new.get("trigger",""),description=new.get("description",""),
                                script=script,before=old.get("operation"),after=action))
        seeds=(3,17,31)
        for seed in seeds:
            x,y=opening(player_data[rid],seed),opening(player_data[c['id']],seed)
            assert x==y,(c['name'],seed,x,y)
        results.append(dict(name=c['name'],id=c['id'],original=source.name,pack=p.name,skills=len(c['skills']),
                            summary=dict(summary),entries=details))
    return results


class ComparePrintings(unittest.TestCase):
    def test_registration_trigger_text_and_three_openings(self):
        report=compare()
        self.assertEqual(len(report),11)
        self.assertEqual(sum(r['skills'] for r in report),56)
        self.assertEqual(sum(r['summary']['plscript'] for r in report),276)
