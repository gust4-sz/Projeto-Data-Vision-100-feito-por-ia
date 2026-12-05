# Consultas analíticas da base operacional

Os exemplos usam placeholders no formato `:parametro` de `sqlalchemy.text`. Vincule os valores ao executar a consulta. Datas representam vendas realizadas e o intervalo é inclusivo. Preço, desconto, faturamento e custo são armazenados em centavos.

## Receita, vendas, unidades e disponibilidade de custo

```sql
SELECT COUNT(DISTINCT s.id) AS vendas,
       COALESCE(SUM(i.quantity), 0) AS unidades,
       COALESCE(SUM(i.total_price), 0) AS receita_centavos,
       CASE WHEN COUNT(*) = COUNT(i.unit_cost)
            THEN SUM(i.unit_cost * i.quantity) END AS custo_centavos
FROM sales AS s
JOIN sale_items AS i ON i.sale_id = s.id
WHERE s.sale_date BETWEEN :inicio AND :fim
  AND s.source = :origem;
```

Cada item contribui com a receita já descontada. A venda é contada uma vez mesmo com vários itens. Se algum item filtrado não tem custo conhecido, os indicadores que dependem dele ficam indisponíveis. O dashboard compara intervalos consecutivos da mesma duração com os mesmos filtros. A variação é `(atual / anterior - 1) × 100`, e uma base anterior zero ou indisponível aparece como `—`.

## Ranking por categoria, cenário e pagamento

```sql
SELECT i.category_name AS categoria,
       SUM(i.total_price) AS receita_centavos,
       SUM(i.quantity) AS unidades
FROM sales AS s
JOIN sale_items AS i ON i.sale_id = s.id
WHERE s.sale_date BETWEEN :inicio AND :fim
  AND s.scenario = :cenario
  AND s.payment_method = :pagamento
GROUP BY i.category_name
ORDER BY receita_centavos DESC, categoria
LIMIT 10;
```

Para incluir todas as origens, formas de pagamento ou cenários, omita o respectivo predicado. Valores históricos ausentes continuam nulos. As rotas de análise operacional aceitam `start`, `end`, `produto`, `categoria`, `vendedor`, `source`, `scenario` e `payment`. Para incluir a comparação, envie `compare=previous` à rota `/api/analytics/overview` ou `/api/bases/growth/analise` com ambas as datas. Os filtros de cenário e pagamento também afetam os rankings e as exportações operacionais.
