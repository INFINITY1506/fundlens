# LinkedIn post (draft, ~150 words)

Ready to post.

---

Most Indian investors I know hold 5 or 6 mutual funds and feel diversified. I wanted to check
whether that's true, so I built FundLens.

You upload your CAMS/KFintech statement, and it shows:
• how much each pair of your funds overlaps
• the stocks and sectors you actually own across all funds combined
• what you pay in fees every year, and the extra cost of Regular plans over Direct

On a sample 7-fund portfolio, four fund pairs overlapped 53–62%, one bank sat in all six analyzed
funds, and Regular plans cost ₹5,280 a year extra.

The hard part was data: every fund house publishes holdings in its own Excel layout, so I wrote
one parser for the shared SEBI template plus small adapters. Statements are processed in memory
and never stored.

Python, pandas, Streamlit, 146 tests.

Try it: https://fundlens-783086777020.asia-south1.run.app/?sample=1
Code: https://github.com/INFINITY1506/fundlens

Informational only, not investment advice.

#Python #DataEngineering #PersonalFinance #MutualFunds
