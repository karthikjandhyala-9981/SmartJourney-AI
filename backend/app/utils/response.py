from flask import jsonify


def success_response(data=None, message="Success", status=200):
    """
    Generate a standardized success JSON response.
    """
    response_body = {
        "success": True,
        "message": message,
        "data": data
    }
    return jsonify(response_body), status


def error_response(message="An error occurred", status=400, errors=None):
    """
    Generate a standardized error JSON response.
    """
    response_body = {
        "success": False,
        "error": message,
        "message": message
    }
    if errors is not None:
        response_body["errors"] = errors

    return jsonify(response_body), status
