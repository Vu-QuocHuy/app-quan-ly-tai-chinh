import re, unicodedata

digits = "không một hai ba bốn năm sáu bảy tám chín".split()


def spoken(n):
    if n < 10:
        return [digits[n]]
    if n >= 100:
        h, r = divmod(n, 100)
        return [digits[h], "trăm"] + (["linh"] if 0 < r < 10 else []) + (spoken(r) if r else [])
    t, u = divmod(n, 10)
    prefix = ["mười"] if t == 1 else [digits[t], "mươi"]
    return prefix + ([] if not u else ["lăm" if u == 5 else "mốt" if u == 1 and t > 1 else digits[u]])


def tone(word):
    for pair in ("oa", "oe", "uy"):
        if pair == "uy" and word.startswith("qu"):
            continue
        for mark in "\u0300\u0301\u0309\u0303\u0323":
            old = unicodedata.normalize("NFC", pair[0]+mark+pair[1])
            if word.endswith(old):
                return word[:-2] + unicodedata.normalize("NFC", pair+mark)
    return word


def words(s, stage):
    if stage == 4:
        s = re.sub(r"<unk>\s*$", "", s)
    w = re.findall(r"\w+", unicodedata.normalize("NFC", s).lower())
    if stage >= 1:
        w = [v for x in w for v in (spoken(int(x)) if re.fullmatch(r"0|[1-9][0-9]{0,2}", x) else [x])]
    if stage >= 2:
        w = list(map(tone, w))
    if stage == 3:
        w = ["không" if x == "hông" else x for x in w]
    return w


def align(a,b):
    d = [list(range(len(b)+1))]
    for i,x in enumerate(a,1):
        q = [i]
        for j,y in enumerate(b,1):
            q.append(min(q[-1]+1,d[-1][j]+1,d[-1][j-1]+(x!=y)))
        d.append(q)
    i,j = len(a),len(b)
    while i or j:
        if i and j and d[i][j] == d[i-1][j-1]+(a[i-1]!=b[j-1]):
            i,j = i-1,j-1
            if a[i]!=b[j]:
                yield ("sub",a[i],b[j])
        elif i and d[i][j]==d[i-1][j]+1:
            i-=1
            yield ("del",a[i],"")
        else:
            j-=1
            yield ("ins","",b[j])
