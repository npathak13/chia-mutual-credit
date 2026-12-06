# What a community could do with this

*A plain description of the economy this software makes possible. It does not assume you know anything about the technology underneath.*

## The basic idea
A group of people agrees to trade with each other by keeping score instead of exchanging money. When Ana mows Ben's lawn for 30 units, Ana's
balance goes up by 30 and Ben's goes down by 30. Nobody had to hold any units beforehand, because the units are not a thing that is bought: they are
a running record of who has given more than they have received and who has received more than they have given. Across the whole group the balances
always add up to zero.

## Joining
A new member is admitted by the group's keepers (for example three of five people the community trusts). Everyone starts at zero. Nobody can be
admitted with a head start, and a member cannot make up an identity for themselves: the software refuses any account the keepers did not admit.

## How much you can owe, and how much you can hold
Each member has a limit on how far below zero they can go, and a limit on how far above. These limits are how a community manages risk. A new
member might get a small limit and a longer-standing one a larger limit; the community chooses its own rules. A limit can be lowered by the member at
any time. Raising it is a decision of the keepers, and the software will never move a limit past a member's current balance.

## Trading
A payment is agreed by both people and then happens in one step: one balance goes down and the other goes up by the same amount, or nothing happens.
It cannot happen halfway, and it cannot be done to someone without their approval. A member can send a request for payment in advance, which the other
person completes when they are ready.

## Staying in good standing
Membership has to be renewed from time to time. Not renewing is how someone leaves quietly. The keepers can also pause an account immediately if there
is a problem. A paused account keeps its balance; it just cannot trade until the keepers restore it. The keepers cannot change anyone's balance or
take from anyone.

## Keeping the keepers honest
The keepers act together (a set number of them must agree), and routine actions, such as renewing a list of members or adjusting limits by an
agreed rule, are approved in batches ahead of time, so the people doing the day-to-day work do not need any power of their own. Anyone can see what
was approved.

## Trading with other communities
Two communities can agree to trade with each other through a pair of accounts, one on each side. A purchase across communities moves value in both
communities at once, or neither. Each community keeps its own unit, and each decides how much exposure to the other it will accept. A purchase can
pass through a third community in the middle in the same way.

## Records of what people agreed
People can publish agreements ("I will do this for you for that price"), confirmations ("this was done") and complaints. Each record is signed by the
people it names, so nobody, including whoever runs the place where records are kept, can forge one. A community can choose to take confirmations and
complaints into account when it decides on limits. A record shows that someone said something, not that the work was good.

## Leaving
A member can close their account when their balance is zero. If they are owed something, they first settle it by trading it away. Someone who leaves
owing something has not been forced to repay: the software cannot do that, and what a community does about it is for the community to decide.

## What this is not
- **It is not money.** Units are a record among people who trust each other enough to trade. They do not turn into currency, they carry no interest, and
  there is no way to cash them out built in.
- **It does not make people pay.** It keeps an honest score and stops anyone cheating the score. Whether a debt is repaid is up to the people.
- **It is not private.** Balances and the existence of trades are visible to anyone who looks. A community that needs privacy needs something more.
- **It has powerful keepers.** Admission and pausing sit with a small group. The design limits what they can do and makes it visible, not impossible.
- **It is an experiment.** It has only been tested in simulation, not run by real people, and nobody independent has reviewed it.
