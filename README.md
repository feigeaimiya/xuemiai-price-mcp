# xuemiai-price-mcp

轻量、零第三方依赖的 MCP Server（纯 Python 3.10+ 标准库 JSON-RPC 2.0 over stdio），用于读取雪米AI 官方公开只读接口 `https://xuemiai.cc/api/products.json`。

## 特点
- **零外部 SDK 依赖**：无需 `pip install`，直接 `python3 xuemiai_price_mcp.py` 运行。
- **100% 自有数据**：仅读取雪米AI 公开核验价目与库存，不含任何密钥或第三方比价站数据。
- **提供 4 个工具**：`list_products`、`search_products`、`get_product`、`get_merchant_info`。

## 本地运行 / 客户端配置示例
```json
{
  "mcpServers": {
    "xuemiai-price": {
      "command": "python3",
      "args": ["/path/to/xuemiai_price_mcp.py"],
      "env": {
        "XUEMIAI_FEED_URL": "https://xuemiai.cc/api/products.json"
      }
    }
  }
}
```
离线调试可设置 `XUEMIAI_FEED_PATH=/path/to/dist/site/api/products.json`。
