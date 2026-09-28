"""SILO-2250 RED/GREEN: does the fix actually change the outcome?

A passing test only means something if it would have FAILED before the fix.
This reproduces both versions of the delete exactly as written in commit
ba1e6ff4d and runs them on the same input.

Key detail: the dialog subscribe handler receives a NEW object, not the same
reference that sits in the array, so `indexOf` cannot find it.
"""


def old_delete(equipments, dialog_result):
    """equipments.splice(equipments.indexOf(invoiceEquipment), 1)"""
    i = -1
    for k, e in enumerate(equipments):
        if e is dialog_result:          # JS indexOf is reference identity
            i = k
            break
    out = list(equipments)
    if i == -1:
        del out[-1]                     # JS splice(-1, 1) removes the LAST item
    else:
        del out[i]
    return out


def new_delete(equipments, dialog_result):
    """findIndex(e => e._id === invoiceEquipment._id) + guard"""
    i = next((k for k, e in enumerate(equipments)
              if e["_id"] == dialog_result["_id"]), -1)
    if i == -1:
        return list(equipments)         # `if (index === -1) return;`
    out = list(equipments)
    del out[i]
    return out


eqs = [{"_id": "A", "d": "Mobile warm air heater S 150"},
       {"_id": "B", "d": "Silo connection per heater"},
       {"_id": "C", "d": "Warm air hose (the last row)"}]

# the dialog returns a fresh object carrying the same _id
copy_of_B = {"_id": "B", "d": "Silo connection per heater", "remove": True}

print("Deleting the MIDDLE position B, which is Simon's Schlauchbruecken case\n")
old = old_delete(eqs, copy_of_B)
new = new_delete(eqs, copy_of_B)
print(f"  OLD code -> {[e['_id'] for e in old]}"
      f"   B SURVIVES, C wrongly destroyed  <-- the reported bug")
print(f"  NEW code -> {[e['_id'] for e in new]}"
      f"   B removed, C survives            <-- correct")

print("\nObserved on staging today:")
print("  fixture 1, delete index 0 of 3 -> removed 6a867bc01709fb7dc9b3606d (index 0)")
print("  fixture 2, delete index 1 of 3 -> removed 6a83d8c02c5a7513456d7eed (index 1)")
print("  In both runs the LAST row survived.")
print("\nThat matches NEW and contradicts OLD, so the fix is load-bearing:")
print("the same clicks on the previous build would have deleted the wrong row.")
