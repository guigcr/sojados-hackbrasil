# Contract and roll notes

This demo uses continuous / proxy price series. A production version on a dairy
desk would extend to contract-specific data and roll logic.

- **Milk:** CME Class III and Class IV milk futures (monthly contracts).
- **Butter / Cheese / NFDM:** CME dairy products.
- **Feed:** CME corn, soybean meal, soybeans, wheat.
- **Venues referenced in the JD:** CME, ICE, SGX, EEX.

## Why roll logic matters
Futures expire monthly, so a continuous series must be stitched from successive
contracts. The **nearby** contract is most liquid but rolls into the **next**
contract before expiry; naive stitching creates artificial jumps at the roll.
Production use needs an explicit rolling window (e.g., roll N days before
first-notice/expiry) and back-adjustment so returns are not contaminated by roll
gaps. This version intentionally uses continuous/proxy data for demonstration and
flags the extension rather than faking contract-level sophistication.
