"""Run one local instance, without reload or multiple worker processes."""
import argparse
import uvicorn


def main():
    parser = argparse.ArgumentParser(description="Restaurant AI local server")
    parser.add_argument("--port", type=int, default=8768)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be 1..65535")
    uvicorn.run("backend.main:app", host="127.0.0.1", port=args.port,
                workers=1, reload=False, access_log=False)


if __name__ == "__main__":
    main()
