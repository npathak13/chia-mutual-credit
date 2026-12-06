"""Dependency-free reference checks; NOT a CLVM or consensus test."""
import hashlib
import unittest
from dataclasses import dataclass
from random import Random

def atom(i):
    if isinstance(i, bytes): return i
    if i == 0: return b''
    n = (i.bit_length()+8)//8
    out = i.to_bytes(n, 'big', signed=True)
    while len(out)>1 and int.from_bytes(out[1:], 'big', signed=True)==i: out=out[1:]
    return out

def h(x): return hashlib.sha256(x).digest()
def ah(x): return h(b'\x01'+atom(x))
def ph(a,b): return h(b'\x02'+a+b)
def l(*xs):
    out=b''
    for x in reversed(xs): out=(x,out)
    return out

def th(x): return ph(th(x[0]),th(x[1])) if isinstance(x,tuple) else ah(x)
def curry(mod,args):
    env=1
    for arg in reversed(args): env=l(4,(1,arg),env)
    return l(2,(1,mod),env)
def curry_hash(mod,args):
    env=ah(1)
    for arg in reversed(args): env=ph(ah(4),ph(ph(ah(1),arg),ph(env,ah(0))))
    return ph(ah(2),ph(ph(ah(1),mod),ph(env,ah(0))))

@dataclass(frozen=True)
class Account:
    balance:int=0
    floor:int=-100
    ceiling:int=100

def trade(a,b,amount,*,authorized=True,matched=True):
    if not authorized or not matched or not 0<amount<2**63: raise ValueError
    x,y=a.balance-amount,b.balance+amount
    if not (a.floor<=x<=a.ceiling and b.floor<=y<=b.ceiling): raise ValueError
    return Account(x,a.floor,a.ceiling),Account(y,b.floor,b.ceiling)

class Tests(unittest.TestCase):
    def test_curry_hash(self):
        mod=l(1,b'example'); config=l(b'a',b'b',-100,100)
        for balance in [-32769,-128,-1,0,127,128,32768]:
            args=[th(mod),config,0,balance]
            self.assertEqual(th(curry(mod,args)),curry_hash(th(mod),list(map(th,args))))
    def test_transfer(self):
        a,b=trade(Account(),Account(),30)
        self.assertEqual((a.balance,b.balance),(-30,30))
        b,a=trade(b,a,20)
        self.assertEqual((a.balance,b.balance),(-10,10))
    def test_multilateral(self):
        a,b,c=Account(),Account(),Account()
        b,a=trade(b,a,30)
        a,c=trade(a,c,20)
        self.assertEqual((a.balance,b.balance,c.balance),(10,-30,20))
    def test_random_multilateral(self):
        rng=Random(4321); accounts=[Account() for _ in range(30)]
        for _ in range(10000):
            i,j=rng.sample(range(len(accounts)),2)
            try: accounts[i],accounts[j]=trade(accounts[i],accounts[j],rng.randint(1,200))
            except ValueError: pass
            self.assertEqual(sum(a.balance for a in accounts),0)
            self.assertTrue(all(-100<=a.balance<=100 for a in accounts))
    def test_bounds(self):
        a,b=trade(Account(),Account(),100)
        self.assertRaises(ValueError,trade,a,b,1)
        self.assertRaises(ValueError,trade,Account(),Account(99),2)
    def test_invalid(self):
        for amt in (0,-1,2**63): self.assertRaises(ValueError,trade,Account(),Account(),amt)
        self.assertRaises(ValueError,trade,Account(),Account(),1,authorized=False)
        self.assertRaises(ValueError,trade,Account(),Account(),1,matched=False)
    def test_random_conservation(self):
        rng=Random(1234); a=b=Account()
        for _ in range(10000):
            n=rng.randrange(-150,151)
            try:
                if n>0: a,b=trade(a,b,n)
                else: b,a=trade(b,a,-n)
            except ValueError: pass
            self.assertEqual(a.balance+b.balance,0)
            self.assertTrue(-100<=a.balance<=100 and -100<=b.balance<=100)

if __name__=='__main__': unittest.main(verbosity=2)
