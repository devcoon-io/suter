import sys
sys.path.insert(0,"."); sys.dont_write_bytecode=True
import importlib.util
spec=importlib.util.spec_from_file_location("bt","tests/invoicing/test_billing_arithmetic_audit_set.py")
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

def probe(name, template):
    out=[]
    def step(s, st, page=None, details=None): out.append((st,s))
    m.audit_template(template, name, out, step)
    fails=[(st,s) for st,s in out if st=="fail"]
    print(f"--- {name}: {len(fails)} fail(s) ---")
    for st,s in fails: print("    " + s)
    if not fails: print("    NO FAILURE RAISED  <-- test would be BLIND here")
    print()

def line(price, days, disc, total, eid="E1"):
    return {"equipment":{"_id":eid,"price":price,"discount":disc},"days":days,"total":total}

probe("SILO-2205 additive (600 x 2.5 -> 1502.5)", {"equipments":[line(600,2.5,0,1502.5)]})
probe("SILO-2208 not multiplied through (11 x 0.47)", {"equipments":[line(0.47,11,0,0.47)]})
probe("SILO-2206 billed zero on live line", {"equipments":[line(58,11,0,0)]})
probe("SILO-2209 same article twice", {"equipments":[line(58,5,10,261,"DUP"), line(58,5,10,261,"DUP")]})
probe("discount silently dropped", {"equipments":[line(58,5,10,290,"X")]})
probe("CONTROL correct data", {"equipments":[line(58,5,10,261,"A"), line(14,5,10,63,"B")]})
