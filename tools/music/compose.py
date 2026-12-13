"""Original 'secret reveal' bed: fast repeating piano ostinato + strings + choir + soft low kicks (MIDI -> FluidR3 GM)."""
import sys, pretty_midi as pm
var, out = sys.argv[1], sys.argv[2]
n = pm.note_name_to_number
if var == "a":   # B minor, i - VI - iv - V
    bpm = 90
    bars = [("B3","D4","F#4"), ("G3","B3","D4"), ("E3","G3","B3"), ("F#3","A#3","C#4")]
elif var == "b": # E minor, i - VI - III - VII
    bpm = 86
    bars = [("E4","G4","B4"), ("C4","E4","G4"), ("G3","B3","D4"), ("D4","F#4","A4")]
else:            # A minor, i - iv - VI - V
    bpm = 94
    bars = [("A3","C4","E4"), ("D4","F4","A4"), ("F3","A3","C4"), ("E3","G#3","B3")]
e = 60 / bpm / 2          # eighth note
bar = 8 * e
mid = pm.PrettyMIDI(initial_tempo=bpm)
piano = pm.Instrument(program=0)        # Acoustic Grand
strings = pm.Instrument(program=48)     # String Ensemble 1
cellos = pm.Instrument(program=42)      # Cello
choir = pm.Instrument(program=52)       # Choir Aahs
drums = pm.Instrument(program=0, is_drum=True)
TOTAL = 32
# ostinato shapes over the chord (indexes into triad, 3 = octave of root); fast repeating notes
shapes = [[2,0,2,0,2,0,1,0], [2,1,2,1,2,1,0,1], [3,2,1,2,3,2,1,2], [2,0,2,0,1,0,1,2]]
for b in range(TOTAL):
    t0 = b * bar
    ch = [n(x) for x in bars[b % 4]] + [n(bars[b % 4][0]) + 12]
    shp = shapes[(b // 4) % 4] if b >= 8 else shapes[0]
    for k, idx in enumerate(shp):
        vel = 72 if k == 0 else (58 if k % 2 == 0 else 48)
        p = ch[idx] + (12 if b >= 24 and k % 2 == 1 else 0)
        piano.notes.append(pm.Note(vel, p, t0 + k*e, t0 + k*e + e*0.9))
        if b >= 16:  # sixteenth pickups for a faster, more urgent feel
            if k in (3, 7):
                piano.notes.append(pm.Note(40, p, t0 + k*e + e/2, t0 + k*e + e*0.95))
    # left hand: low root on beat 1 and 3
    piano.notes.append(pm.Note(60, ch[0] - 12, t0, t0 + 4*e))
    piano.notes.append(pm.Note(50, ch[0] - 12, t0 + 4*e, t0 + 8*e))
    if b >= 4:
        sv = 42 + min(30, (b - 4) * 2)
        for p in (ch[0] - 12, ch[2] - 12, ch[1]):
            strings.notes.append(pm.Note(sv, p, t0, t0 + bar + 0.05))
        cellos.notes.append(pm.Note(sv, ch[0] - 24, t0, t0 + bar))
    if b >= 12:
        cv = 45 + min(25, (b - 12) * 2)
        for p in (ch[0] + 12, ch[2]):
            choir.notes.append(pm.Note(cv, p, t0, t0 + bar + 0.05))
    if b >= 4:   # soft low kicks, hip-hop pattern
        for k in ([0, 3, 5] if b % 2 == 0 else [0, 2, 6]):
            drums.notes.append(pm.Note(70 if k == 0 else 55, 36, t0 + k*e, t0 + k*e + 0.1))
    if b >= 8 and b % 8 == 7:
        drums.notes.append(pm.Note(50, 49, t0 + 7*e, t0 + 8*e))  # soft cymbal swell into next section
mid.instruments += [piano, strings, cellos, choir, drums]
mid.write(out)
print(f"{TOTAL*bar:.1f}s")
