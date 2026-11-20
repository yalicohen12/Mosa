class DataError(Exception):
    code = "data_error"

    def __init__(self, message: str = ""):
        super().__init__(message)
        self.message = message


class TickerNotFound(DataError): code = "ticker_not_found"
class EdgarUnavailable(DataError): code = "edgar_unavailable"
class NoFinancials(DataError): code = "no_financials"
class PriceUnavailable(DataError): code = "price_unavailable"
class MacroUnavailable(DataError): code = "macro_unavailable"
class InsufficientHistory(DataError): code = "insufficient_history"
