"""
测试API路由
"""
from fastapi import FastAPI

app = FastAPI()

@app.get("/test")
def route_test():
    return {"message": "Hello World"}

@app.get("/api/test")
def api_test():
    return {"message": "API Test"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
