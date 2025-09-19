from flask import Flask, request, jsonify
import mysql.connector
import json
import re
from config import DB_CONFIG  

app = Flask(__name__)


def get_db_connection():
    return mysql.connector.connect(**DB_CONFIG)



@app.route("/upload", methods=["POST"])

def upload():
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    file = request.files["file"]
    if not file.filename.endswith(".json"):
        return jsonify({"error": "File must be JSON"}), 400

    try:
        data = json.load(file)
    except Exception as e:
        return jsonify({"error": f"Invalid JSON file: {str(e)}"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    for key, recipe in data.items():
        if recipe is None or not isinstance(recipe, dict):
            return jsonify({"error": f"Invalid recipe entry at key {key}"}), 400


        nutrients = recipe.get("nutrients") or {}
        cursor.execute("""
            INSERT INTO nutrients (calories, carbohydrateContent, cholesterolContent, fiberContent,
                                   proteinContent, saturatedFatContent, sodiumContent,
                                   sugarContent, fatContent, unsaturatedFatContent)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            nutrients.get("calories"),
            nutrients.get("carbohydrateContent"),
            nutrients.get("cholesterolContent"),
            nutrients.get("fiberContent"),
            nutrients.get("proteinContent"),
            nutrients.get("saturatedFatContent"),
            nutrients.get("sodiumContent"),
            nutrients.get("sugarContent"),
            nutrients.get("fatContent"),
            nutrients.get("unsaturatedFatContent")
        ))
        nutrients_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO recipes (continent, country_state, cuisine, title, url,
                                 rating, total_time, prep_time, cook_time,
                                 description, serves, nutrients_id)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (
            recipe.get("Contient"),  
            recipe.get("Country_State"),
            recipe.get("cuisine"),
            recipe.get("title"),
            recipe.get("URL"),
            recipe.get("rating"),
            recipe.get("total_time"),
            recipe.get("prep_time"),  
            recipe.get("cook_time"),
            recipe.get("description"),
            recipe.get("serves"),
            nutrients_id
        ))
        recipe_id = cursor.lastrowid

        for ing in recipe.get("ingredients", []):
            cursor.execute(
                "INSERT INTO ingredients (recipe_id, name) VALUES (%s,%s)",
                (recipe_id, ing)
            )


        for step in recipe.get("instructions", []):
            cursor.execute(
                "INSERT INTO instructions (recipe_id, step) VALUES (%s,%s)",
                (recipe_id, step)
            )

    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({"message": "Recipes uploaded successfully!"}), 200


@app.route("/api/recipes", methods=["GET"])
def get_recipes():
    page = int(request.args.get("page", 1))


    if page < 1:
        page = 1
    if page > 100:
        page = 100

    per_page = 10
    offset = (page - 1) * per_page

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)


    cursor.execute("SELECT COUNT(*) as total FROM recipes")
    total_recipes = cursor.fetchone()["total"]
    total_pages = min((total_recipes + per_page - 1) // per_page, 10)

    cursor.execute("""
        SELECT r.*, n.calories, n.carbohydrateContent, n.cholesterolContent,
               n.fiberContent, n.proteinContent, n.saturatedFatContent,
               n.sodiumContent, n.sugarContent, n.fatContent, n.unsaturatedFatContent
        FROM recipes r
        JOIN nutrients n ON r.nutrients_id = n.id
        LIMIT %s OFFSET %s
    """, (per_page, offset))
    recipes = cursor.fetchall()

    for recipe in recipes:
        recipe_id = recipe["id"]

        cursor.execute("SELECT name FROM ingredients WHERE recipe_id=%s", (recipe_id,))
        recipe["ingredients"] = [row["name"] for row in cursor.fetchall()]

        cursor.execute("SELECT step FROM instructions WHERE recipe_id=%s", (recipe_id,))
        recipe["instructions"] = [row["step"] for row in cursor.fetchall()]

        recipe["nutrients"] = {
            "calories": recipe.pop("calories"),
            "carbohydrateContent": recipe.pop("carbohydrateContent"),
            "cholesterolContent": recipe.pop("cholesterolContent"),
            "fiberContent": recipe.pop("fiberContent"),
            "proteinContent": recipe.pop("proteinContent"),
            "saturatedFatContent": recipe.pop("saturatedFatContent"),
            "sodiumContent": recipe.pop("sodiumContent"),
            "sugarContent": recipe.pop("sugarContent"),
            "fatContent": recipe.pop("fatContent"),
            "unsaturatedFatContent": recipe.pop("unsaturatedFatContent"),
        }

    cursor.close()
    conn.close()
    return jsonify({
        "page": page,
        "per_page": per_page,
        "total_recipes": total_recipes,
        "total_pages": total_pages,
        "recipes": recipes
    })



@app.route("/api/recipes/search", methods=["GET"])
def search_recipes():
    filters = []
    values = []


    calories = request.args.get("calories")
    if calories:
        m = re.match(r"(<=|>=|=)(\d+)", calories)
        if m:
            op, val = m.groups()
            filters.append(f"n.calories {op} %s")
            values.append(int(val))


    title = request.args.get("title")
    if title:
        filters.append("r.title LIKE %s")
        values.append(f"%{title}%")


    cuisine = request.args.get("cuisine")
    if cuisine:
        filters.append("r.cuisine = %s")
        values.append(cuisine)


    total_time = request.args.get("total_time")
    if total_time:
        m = re.match(r"(<=|>=|=)(\d+)", total_time)
        if m:
            op, val = m.groups()
            filters.append(f"r.total_time {op} %s")
            values.append(int(val))


    rating = request.args.get("rating")
    if rating:
        m = re.match(r"(<=|>=|=)(\d+(\.\d+)?)", rating)
        if m:
            op, val, _ = m.groups()
            filters.append(f"r.rating {op} %s")
            values.append(float(val))

    query = """
        SELECT r.id, r.title, r.cuisine, r.rating, r.prep_time, r.cook_time,
               r.total_time, r.description,
               n.calories, n.carbohydrateContent, n.cholesterolContent,
               n.fiberContent, n.proteinContent, n.saturatedFatContent,
               n.sodiumContent, n.sugarContent, n.fatContent, n.unsaturatedFatContent
        FROM recipes r
        JOIN nutrients n ON r.nutrients_id = n.id
    """

    if filters:
        query += " WHERE " + " AND ".join(filters)

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(query, values)
    results = cursor.fetchall()

    for recipe in results:
        recipe["nutrients"] = {
            "calories": recipe.pop("calories"),
            "carbohydrateContent": recipe.pop("carbohydrateContent"),
            "cholesterolContent": recipe.pop("cholesterolContent"),
            "fiberContent": recipe.pop("fiberContent"),
            "proteinContent": recipe.pop("proteinContent"),
            "saturatedFatContent": recipe.pop("saturatedFatContent"),
            "sodiumContent": recipe.pop("sodiumContent"),
            "sugarContent": recipe.pop("sugarContent"),
            "fatContent": recipe.pop("fatContent"),
            "unsaturatedFatContent": recipe.pop("unsaturatedFatContent"),
        }

    cursor.close()
    conn.close()
    return jsonify({"data": results})



if __name__ == "__main__":
    app.run(debug=True)