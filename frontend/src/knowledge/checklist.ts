export interface Question { id: string; text: string }
export const CHECKLIST: { title: string; learn: string; items: Question[] }[] = [
  {
    title: "Do I understand the business?", learn: "process",
    items: [
      { id: "explain", text: "Can I explain in two minutes how it makes money?" },
      { id: "drivers", text: "Do I know the two or three numbers that drive its profit?" },
      { id: "customers", text: "Is it free of dependence on one customer, supplier or product?" },
      { id: "tenk", text: "Have I read the latest annual report, including risks and notes?" },
      { id: "variant", text: "Can I say what I see that the market does not, and why the chance exists?" },
    ],
  },
  {
    title: "Is there a moat?", learn: "moat",
    items: [
      { id: "entry", text: "Would it be hard for a well-funded newcomer to copy this business?" },
      { id: "share", text: "Has its market share been stable or rising for five years?" },
      { id: "price", text: "Can it raise prices without losing customers?" },
      { id: "switch", text: "Is it costly or annoying for customers to switch away?" },
      { id: "scale", text: "Does being bigger make it cheaper per unit or better for users?" },
      { id: "rivals", text: "Do competitors behave rationally, without price wars?" },
      { id: "disrupt", text: "Is it safe from a cheaper, simpler product that is good enough?" },
    ],
  },
  {
    title: "Fisher's questions about growth and people", learn: "fisher",
    items: [
      { id: "market", text: "Is there room for several more years of sales growth?" },
      { id: "newproducts", text: "Is management building the products that come after today's?" },
      { id: "research", text: "Is research productive for the company's size?" },
      { id: "sales", text: "Is the sales organization above average?" },
      { id: "marginplan", text: "Is it doing something concrete to keep or raise margins?" },
      { id: "talent", text: "Do people want to work there, and is management deep?" },
      { id: "candid", text: "Does management speak openly when things go wrong?" },
      { id: "integrity", text: "Do I trust management without question?" },
    ],
  },
  {
    title: "Does the CEO allocate capital like an owner?", learn: "outsiders",
    items: [
      { id: "ranks", text: "Does management compare returns across all uses of cash?" },
      { id: "hurdle", text: "Does it say what return a project must earn?" },
      { id: "buyback", text: "Does it buy back shares when they are cheap, not only when cash is high?" },
      { id: "deals", text: "Have past acquisitions earned more than they cost?" },
      { id: "pay", text: "Is pay tied to per-share value and return on capital, not size?" },
      { id: "own", text: "Do managers own meaningful stock they paid for?" },
    ],
  },
  {
    title: "Before I act", learn: "margin-of-safety",
    items: [
      { id: "safety", text: "Is the price well below a cautious estimate of value?" },
      { id: "wrong", text: "Have I written down what would prove me wrong?" },
      { id: "catalyst", text: "Is there something that could close the gap between price and value?" },
      { id: "survive", text: "Could the company survive a bad two-year recession?" },
      { id: "size", text: "Is the position small enough that being wrong will not hurt me badly?" },
      { id: "calm", text: "Would I still hold it if the price fell 30% with no news?" },
    ],
  },
];
