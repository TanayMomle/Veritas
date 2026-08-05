"""HTTP surface."""


@app.post("/v1/widgets")
def create_widget(payload):
    """Create a widget."""
    return payload


@app.get("/v1/widgets")
def list_widgets():
    """List every widget."""
    return []


@app.delete("/v1/widgets/{id}")
def delete_widget(widget_id):
    """Delete a widget."""
    return widget_id
