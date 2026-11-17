/*
 * Quote-only Zerodha connection check. This algorithm must never place orders.
 */
using QuantConnect.Algorithm;
using QuantConnect.Data;

namespace QuantConnect.Algorithm.CSharp;

public class ZerodhaConnectionSmokeTestAlgorithm : QCAlgorithm
{
    private Symbol _reliance = null!;
    private bool _receivedData;

    public override void Initialize()
    {
        SetAccountCurrency("INR");
        SetCash(100000);
        _reliance = AddEquity("RELIANCE", Resolution.Minute, Market.India).Symbol;
        Debug("Zerodha quote-only smoke test initialized. No orders will be submitted.");
    }

    public override void OnData(Slice slice)
    {
        if (_receivedData || !slice.Bars.TryGetValue(_reliance, out var bar))
        {
            return;
        }

        _receivedData = true;
        Debug($"Received RELIANCE data at {Time:u}; close: {bar.Close}. No orders submitted.");
    }
}
