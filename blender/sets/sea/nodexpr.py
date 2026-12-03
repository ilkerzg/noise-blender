import bpy


class NB:
    def __init__(self, tree, x0=0, y0=0):
        self.tree = tree
        self.geo = tree.bl_idname == "GeometryNodeTree"
        self.n = 0
        self.x0, self.y0 = x0, y0

    def node(self, idname, **props):
        nd = self.tree.nodes.new(idname)
        col, row = divmod(self.n, 40)
        nd.location = (self.x0 + col * 220, self.y0 - row * 120)
        nd.hide = True
        self.n += 1
        for k, v in props.items():
            setattr(nd, k, v)
        return nd

    def sock(self, s):
        return Val(self, s)

    def vsock(self, s):
        return Vec(self, s)

    def link(self, v, inp):
        if isinstance(v, (int, float)):
            inp.default_value = v
        elif isinstance(v, (tuple, list)):
            inp.default_value = v
        else:
            self.tree.links.new(v.s, inp)

    def _in(self, inp, v):
        if isinstance(v, (Val, Vec)):
            self.tree.links.new(v.s, inp)
            return
        dv = getattr(inp, "default_value", None)
        n = len(dv) if dv is not None and hasattr(dv, "__len__") else 0
        if isinstance(v, (tuple, list)):
            v = tuple(float(c) for c in v)
            inp.default_value = v + (1.0,) * (n - len(v)) if n > len(v) else v[:n] if n else v
        elif n:
            inp.default_value = (float(v),) * n
        else:
            inp.default_value = float(v)

    def math(self, op, a, b=None, c=None, clamp=False):
        nd = self.node("ShaderNodeMath", operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self._in(nd.inputs[i], v)
        return Val(self, nd.outputs[0])

    def vmath(self, op, a, b=None, c=None, out=0):
        nd = self.node("ShaderNodeVectorMath", operation=op)
        for i, v in enumerate((a, b, c)):
            if v is not None:
                self._in(nd.inputs[i], v)
        return Vec(self, nd.outputs[out]) if out == 0 and op not in ("DOT_PRODUCT", "LENGTH", "DISTANCE") else \
            Val(self, nd.outputs["Value"])

    def c(self, v):
        nd = self.node("ShaderNodeValue")
        nd.outputs[0].default_value = v
        return Val(self, nd.outputs[0])

    def comb(self, x, y, z=0.0):
        nd = self.node("ShaderNodeCombineXYZ")
        for i, v in enumerate((x, y, z)):
            self._in(nd.inputs[i], v)
        return Vec(self, nd.outputs[0])

    def sep(self, v):
        nd = self.node("ShaderNodeSeparateXYZ")
        self._in(nd.inputs[0], v)
        return Val(self, nd.outputs[0]), Val(self, nd.outputs[1]), Val(self, nd.outputs[2])

    def smooth(self, e0, e1, x):
        if isinstance(e0, (int, float)) and isinstance(e1, (int, float)) and e0 > e1:
            return 1.0 - self.smooth(e1, e0, x)
        nd = self.node("ShaderNodeMapRange", interpolation_type="SMOOTHSTEP", clamp=True)
        self._in(nd.inputs["Value"], x)
        self._in(nd.inputs["From Min"], e0)
        self._in(nd.inputs["From Max"], e1)
        return Val(self, nd.outputs["Result"])

    def mix(self, a, b, t):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return t * (b - a) + a
        return a + (b - a) * t

    def where(self, cond, a, b):
        return self.mix(b, a, cond)

    def lt(self, a, b):
        return self.math("LESS_THAN", a, b)

    def gt(self, a, b):
        return self.math("GREATER_THAN", a, b)

    def max(self, a, b):
        return _num2(self, "MAXIMUM", a, b, max)

    def min(self, a, b):
        return _num2(self, "MINIMUM", a, b, min)

    def clamp(self, x, lo=0.0, hi=1.0):
        nd = self.node("ShaderNodeClamp")
        self._in(nd.inputs["Value"], x)
        self._in(nd.inputs["Min"], lo)
        self._in(nd.inputs["Max"], hi)
        return Val(self, nd.outputs[0])

    def atan2(self, y, x):
        return self.math("ARCTAN2", y, x)


def _num2(b, op, x, y, fn):
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return fn(x, y)
    return b.math(op, x, y)


class Val:
    def __init__(self, b, s):
        self.b, self.s = b, s

    def _op(self, op, o, rev=False):
        if isinstance(o, (int, float)):
            if op == "MULTIPLY" and o == 1:
                return self
            if op in ("ADD", "SUBTRACT") and o == 0 and not rev:
                return self
        return self.b.math(op, o, self) if rev else self.b.math(op, self, o)

    def __add__(self, o): return self._op("ADD", o)
    def __radd__(self, o): return self._op("ADD", o, True)
    def __sub__(self, o): return self._op("SUBTRACT", o)
    def __rsub__(self, o): return self._op("SUBTRACT", o, True)
    def __mul__(self, o):
        if isinstance(o, Vec):
            return o * self
        return self._op("MULTIPLY", o)
    def __rmul__(self, o): return self._op("MULTIPLY", o, True)
    def __truediv__(self, o): return self._op("DIVIDE", o)
    def __rtruediv__(self, o): return self._op("DIVIDE", o, True)
    def __pow__(self, o): return self._op("POWER", o)
    def __neg__(self): return self.b.math("MULTIPLY", self, -1.0)

    def sin(self): return self.b.math("SINE", self)
    def cos(self): return self.b.math("COSINE", self)
    def exp(self): return self.b.math("EXPONENT", self)
    def log(self): return self.b.math("LOGARITHM", self, 2.718281828)
    def floor(self): return self.b.math("FLOOR", self)
    def fract(self): return self.b.math("FRACT", self)
    def abs(self): return self.b.math("ABSOLUTE", self)
    def sqrt(self): return self.b.math("SQRT", self)
    def sign(self): return self.b.math("SIGN", self)
    def mod(self, m): return self.b.math("FLOORED_MODULO", self, m)
    def max(self, o): return self.b.math("MAXIMUM", self, o)
    def min(self, o): return self.b.math("MINIMUM", self, o)
    def clamp(self, lo=0.0, hi=1.0): return self.b.clamp(self, lo, hi)
    def sat(self): return self.b.math("ADD", self, 0.0, clamp=True)


class Vec:
    def __init__(self, b, s):
        self.b, self.s = b, s

    def __add__(self, o): return self.b.vmath("ADD", self, o)
    def __radd__(self, o): return self.b.vmath("ADD", o, self)
    def __sub__(self, o): return self.b.vmath("SUBTRACT", self, o)
    def __rsub__(self, o): return self.b.vmath("SUBTRACT", o, self)

    def __mul__(self, o):
        if isinstance(o, (int, float, Val)):
            nd = self.b.node("ShaderNodeVectorMath", operation="SCALE")
            self.b._in(nd.inputs[0], self)
            self.b._in(nd.inputs["Scale"], o)
            return Vec(self.b, nd.outputs[0])
        return self.b.vmath("MULTIPLY", self, o)

    __rmul__ = __mul__

    def dot(self, o): return self.b.vmath("DOT_PRODUCT", self, o)
    def length(self): return self.b.vmath("LENGTH", self)
    def norm(self): return self.b.vmath("NORMALIZE", self)
    def xyz(self): return self.b.sep(self)
