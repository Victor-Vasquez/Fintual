"""
portfolio_rebalance.py

Clase simple Portfolio + Stock con método de rebalanceo.

Notas de diseño (resumen):
- Cada Stock tiene un método `current_price()` que devuelve el último precio conocido.
- Portfolio mantiene:
    - `stocks`: diccionario de objetos Stock por ticker.
    - `holdings`: diccionario ticker -> cantidad de acciones actualmente en cartera.
    - `allocations`: diccionario ticker -> objetivo en porcentaje (valores entre 0 y 1, suman ~1.0).
- El método `rebalance()` calcula el valor total actual del portafolio, determina el valor objetivo
  por ticker según las `allocations`, y devuelve una lista de órdenes necesarias para alcanzar
  esos objetivos: cuánto comprar (+) o vender (-) en número de acciones.
- Por simplicidad asumimos que no hay comisiones ni impuestos y que se permiten fracciones de acciones
  por defecto (opción `allow_fractional=False` para redondear a enteros).

Ejemplo de uso al final del archivo.
"""

from typing import Dict, List, Tuple


class Stock:
    """Representa una acción simple.

    Atributos:
        ticker (str): símbolo de la acción.
        _price (float): último precio conocido (interno).

    Método principal:
        current_price() -> float: devuelve el último precio conocido.
    """

    def __init__(self, ticker: str, last_price: float):
        self.ticker = ticker
        self._price = float(last_price)

    def current_price(self) -> float:
        """Devuelve el último precio disponible.

        En un escenario real este método consultaría una API externa o una fuente de datos.
        Aquí devolvemos el valor que se pasó al crear/actualizar el objeto.
        """
        return self._price

    def update_price(self, new_price: float) -> None:
        """Actualiza el precio interno (simula llegada de nuevo precio).
        """
        self._price = float(new_price)


class Portfolio:
    """Portfolio con rebalanceo según asignaciones objetivo.

    Estructura:
        stocks: Dict[ticker, Stock] -- objetos Stock disponibles en el portfolio
        holdings: Dict[ticker, float] -- cantidad de acciones actualmente en cartera
        allocations: Dict[ticker, float] -- porcentaje objetivo por ticker (0..1)

    Rebalanceo:
        rebalance(allow_fractional=True) -> List[Tuple[ticker, delta_shares, action]]
        - Calcula el valor total del portfolio.
        - Para cada ticker objetivo calcula el valor objetivo = total_value * pct.
        - Convierte ese valor objetivo en `target_shares = value / price`.
        - delta_shares = target_shares - current_shares -> positivo = comprar, negativo = vender.

    Observaciones:
        - Si hay holdings en tickers que no están en allocations, asumimos objetivo 0 => vender todo.
        - Si allocations contienen tickers no presentes en holdings, asumimos holdings 0 => comprar.
        - No se realiza ninguna ejecución de órdenes: el método solo devuelve la "lista de acciones" a ejecutar.
    """

    def __init__(self,
                 stocks: Dict[str, Stock] = None,
                 holdings: Dict[str, float] = None,
                 allocations: Dict[str, float] = None):
        # Normalizar a diccionarios no nulos
        self.stocks: Dict[str, Stock] = stocks or {}
        self.holdings: Dict[str, float] = holdings or {}
        # allocations deben ser porcentajes en [0,1]. No sumamos ni normalizamos automáticamente
        self.allocations: Dict[str, float] = allocations or {}

    def total_value(self) -> float:
        """Calcula el valor total del portfolio en base a holdings y precios actuales."""
        total = 0.0
        for ticker, shares in self.holdings.items():
            stock = self.stocks.get(ticker)
            if stock is None:
                # Si no tenemos el objeto Stock para ese ticker, skip (o asumir 0)
                continue
            total += shares * stock.current_price()
        return total

    def rebalance(self, allow_fractional: bool = True) -> List[Tuple[str, float, str, float]]:
        """Calcula las órdenes necesarias para rebalancear el portfolio.

        Args:
            allow_fractional: si True permite fracciones de acciones (floats). Si False redondea a enteros.

        Returns:
            List of tuples: (ticker, delta_shares, action, delta_value)
            - ticker: símbolo
            - delta_shares: cantidad de acciones a comprar (+) o vender (-)
            - action: 'BUY' o 'SELL'
            - delta_value: impacto en USD (aprox.) = delta_shares * price
        """
        # Verificar que las allocations sumen un valor razonable. No forzamos sum == 1.0,
        # pero advertimos si la suma es 0 (no hay objetivo)
        total_alloc = sum(self.allocations.values())
        if total_alloc == 0:
            raise ValueError("Las allocations están vacías o suman 0. No hay objetivo para rebalancear.")

        # Calcular valor total actual (incluye solo tickers de holdings). Importante: si hay
        # tickers en allocations que no están en stocks, fallará; por eso validamos abajo.
        total = self.total_value()

        # También es útil considerar tickers que están en allocations pero no en stocks: los incorporamos
        # a `stocks` si faltan, con precio 0 para que el usuario corrija el precio antes de ejecutar.
        for ticker in self.allocations.keys():
            if ticker not in self.stocks:
                # Insertamos un placeholder con precio 0.0 para evitar KeyError y detectar el problema.
                self.stocks[ticker] = Stock(ticker, 0.0)

        # Lista de trades a devolver
        trades: List[Tuple[str, float, str, float]] = []

        # Para cada ticker objetivo, calculamos target_shares
        for ticker, pct in self.allocations.items():
            price = self.stocks[ticker].current_price()
            if price <= 0:
                # No podemos calcular target_shares si precio inválido
                raise ValueError(f"Precio inválido para {ticker}: {price}. Actualiza el precio antes de rebalancear.")

            target_value = total * pct / total_alloc  # si allocations no suman 1 normalizamos por total_alloc
            target_shares = target_value / price
            current_shares = float(self.holdings.get(ticker, 0.0))
            delta_shares = target_shares - current_shares

            if not allow_fractional:
                # Redondear delta a entero (siendo conservadores: round hacia 0)
                # round toward zero: int() truncará hacia 0
                delta_shares = float(int(delta_shares))

            if abs(delta_shares) > 1e-12:  # filtramos cambios despreciables
                action = 'BUY' if delta_shares > 0 else 'SELL'
                delta_value = delta_shares * price
                trades.append((ticker, delta_shares, action, delta_value))

        # Además, tickers que están en holdings pero no en allocations deben venderse (objetivo 0)
        for ticker, current_shares in self.holdings.items():
            if ticker not in self.allocations:
                price = self.stocks.get(ticker).current_price() if self.stocks.get(ticker) else 0.0
                if price <= 0:
                    raise ValueError(f"Precio inválido para {ticker}: {price}. Actualiza el precio antes de rebalancear.")
                delta_shares = -float(current_shares)  # vender todo
                if not allow_fractional:
                    delta_shares = float(int(delta_shares))
                if abs(delta_shares) > 1e-12:
                    trades.append((ticker, delta_shares, 'SELL', delta_shares * price))

        # Ordenamos trades por magnitud de valor absoluto descendente (más relevante primero)
        trades.sort(key=lambda t: abs(t[3]), reverse=True)
        return trades


# --------- Ejemplo de uso (test rápido) ---------
if __name__ == '__main__':
    # Definimos algunos assets con precios
    meta = Stock('META', 380.0)   # precio ejemplo
    appl = Stock('AAPL', 190.0)

    # Portfolio actual: supongamos que tenemos 10 META y 5 AAPL
    holdings = {
        'META': 10.0,
        'AAPL': 5.0,
        # si tuvieras otra acción no objetivo, estaría aquí y el rebalance la vendería
    }

    # Asignación objetivo: 40% META, 60% AAPL
    allocations = {
        'META': 0.4,
        'AAPL': 0.6,
    }

    p = Portfolio(stocks={'META': meta, 'AAPL': appl}, holdings=holdings, allocations=allocations)

    print(f"Valor total actual: ${p.total_value():,.2f}")
    trades = p.rebalance(allow_fractional=True)
    print("Órdenes sugeridas (ticker, delta_shares, action, delta_value):")
    for t in trades:
        print(t)

    # Resultado esperado: si el valor actual no está en proporción 40/60, verás instrucciones BUY/SELL
